"""Read-only GPU identity and telemetry; missing sensors stay null, never zero."""
import csv
import ctypes
import io
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

# CUDA numbers the fastest card first by default. Follow the PCI order instead,
# as nvidia-smi does, in every process started from here.
os.environ['CUDA_DEVICE_ORDER'] = 'PCI_BUS_ID'

LIVE_TIMEOUT = 2
DETECTION_TIMEOUT = 20
VENDORS = {'0x8086': 'Intel', '0x1002': 'AMD', '0x10de': 'NVIDIA'}
_lock = threading.Lock()
_cache = None
_cached_at = 0


def read(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, ValueError):
        return None


def number(path, divisor=1):
    try:
        return round(float(read(path)) / divisor, 1)
    except (TypeError, ValueError):
        return None


def first_number(paths, divisor=1):
    for path in paths:
        value = number(path, divisor)
        if value is not None:
            return value
    return None


def pci_model(bus):
    if not bus or not re.fullmatch(r'[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]', bus):
        return None
    try:
        output = subprocess.run(['lspci', '-D', '-s', bus, '-mm'], capture_output=True,
                                text=True, timeout=2, check=True).stdout
        fields = shlex.split(output)
        return fields[3] if len(fields) >= 4 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def pci_address(value):
    """NVIDIA sometimes reports an 8-digit PCI domain; sysfs uses 4."""
    bus = value.strip().lower()
    return bus[4:] if re.fullmatch(r'[0-9a-f]{8}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]', bus) else bus


def nvidia_readings(timeout=LIVE_TIMEOUT, errors=None):
    fields = 'pci.bus_id,name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw'
    try:
        output = subprocess.run(['nvidia-smi', '--query-gpu=' + fields, '--format=csv,noheader,nounits'],
                                capture_output=True, text=True, timeout=timeout, check=True).stdout
        result = []
        for row in csv.reader(io.StringIO(output), skipinitialspace=True):
            if len(row) != 8:
                continue
            values = []
            for field in row[3:]:
                try:
                    values.append(float(field))
                except ValueError:
                    values.append(None)
            result.append({'pci_bus': pci_address(row[0]), 'name': row[1], 'driver_version': row[2],
                           'memory_total_mib': values[0], 'memory_used_mib': values[1],
                           'utilization_percent': values[2], 'temperature_c': values[3],
                           'power_watts': values[4]})
        return result
    except (OSError, subprocess.SubprocessError) as exc:
        if errors is not None:
            if isinstance(exc, FileNotFoundError):
                errors.append('nvidia-smi no está disponible.')
            elif isinstance(exc, subprocess.TimeoutExpired):
                errors.append(f'nvidia-smi no ha respondido en {timeout} segundos.')
            else:
                lines = (getattr(exc, 'stdout', None) or getattr(exc, 'stderr', None) or str(exc)).strip().splitlines()
                errors.append('nvidia-smi ha fallado: ' + (lines[-1] if lines else 'sin respuesta'))
        return []


def device_number(node):
    try:
        status = node.stat()
    except OSError:
        return None
    return f'{os.major(status.st_rdev)}:{os.minor(status.st_rdev)}' if stat.S_ISCHR(status.st_mode) else None


def render_nodes(drm_root, device_root, char_root):
    """Pair each render node with its card, even if a container renamed the node."""
    nodes, seen = [], set()
    for node in sorted(device_root.glob('renderD*')):
        number = device_number(node)
        if number and number in seen:
            continue
        seen.add(number)
        by_number = char_root / number / 'device' if number else None
        nodes.append((node, by_number if by_number and by_number.exists() else drm_root / node.name / 'device'))
    return nodes


def inventory(drm_root=Path('/sys/class/drm'), device_root=Path('/dev/dri'), char_root=Path('/sys/dev/char'),
              *, timeout=LIVE_TIMEOUT, errors=None):
    devices = []
    nodes = render_nodes(drm_root, device_root, char_root)
    for node, sys_device in nodes:
        vendor_id = read(sys_device / 'vendor')
        device_id = read(sys_device / 'device')
        vendor = VENDORS.get(vendor_id, 'GPU')
        uevent = read(sys_device / 'uevent') or ''
        bus = next((line.partition('=')[2] for line in uevent.splitlines() if line.startswith('PCI_SLOT_NAME=')), None)
        try:
            driver_path = sys_device / 'driver'
            driver = driver_path.resolve().name if driver_path.exists() else None
        except OSError:
            driver = None
        # Card paths carry Intel frequency counters; render paths carry AMD metrics.
        cards = list((sys_device / 'drm').glob('card[0-9]*'))
        frequency_paths = [path for card in cards for path in (
            drm_root / card.name / 'gt_cur_freq_mhz', drm_root / card.name / 'gt/gt0/rps_cur_freq_mhz')]
        max_frequency_paths = [drm_root / card.name / 'gt_max_freq_mhz' for card in cards]
        temp_paths = list((sys_device / 'hwmon').glob('hwmon*/temp1_input'))
        vram = number(sys_device / 'mem_info_vram_total', 1024**2)
        frequency = first_number(frequency_paths)
        if frequency is None:
            frequency = first_number(list((sys_device / 'hwmon').glob('hwmon*/freq1_input')), 1e6)
        if frequency is None:
            selected_clock = re.search(r'([0-9.]+)\s*[Mm][Hh][Zz]\s*\*', read(sys_device / 'pp_dpm_sclk') or '')
            frequency = float(selected_clock.group(1)) if selected_clock else None
        device = {'device': str(node), 'pci_bus': bus, 'vendor': vendor,
                  'vendor_id': vendor_id, 'device_id': device_id,
                  'name': pci_model(bus) or f'{vendor} GPU · PCI {device_id or "desconocido"}',
                  'driver': driver, 'driver_version': None,
                  'memory_type': 'Compartida con el sistema' if vendor == 'Intel' and not vram else 'VRAM' if vram else 'No expuesta',
                  'memory_total_mib': vram,
                  'memory_used_mib': number(sys_device / 'mem_info_vram_used', 1024**2),
                  'frequency_mhz': frequency,
                  'max_frequency_mhz': first_number(max_frequency_paths),
                  'temperature_c': first_number(temp_paths, 1000),
                  'utilization_percent': number(sys_device / 'gpu_busy_percent'), 'power_watts': None}
        if vendor == 'AMD':
            device['gtt_total_mib'] = number(sys_device / 'mem_info_gtt_total', 1024**2)
            device['gtt_used_mib'] = number(sys_device / 'mem_info_gtt_used', 1024**2)
        devices.append(device)
    extra_nvidia = nvidia_metrics()
    package_temp = package_temperature()
    package_watts = package_power()
    for device, (_, sys_device) in zip(devices, nodes):
        if device['vendor'] == 'Intel' and package_temp is not None:
            device['package_temperature_c'] = package_temp
        if device['vendor'] == 'Intel' and package_watts is not None:
            device['package_power_watts'] = package_watts
        power_paths = [file for pattern in ('hwmon*/power1_average', 'hwmon*/power1_input') for file in (sys_device / 'hwmon').glob(pattern)]
        device['power_watts'] = first_number(power_paths, 1e6)
        if device['utilization_percent'] is not None:
            device['engines'] = {'GPU general': device['utilization_percent']}
            device['engines_scope'] = 'Total de la GPU · incluye otras aplicaciones'
    for index, reading in enumerate(sorted(nvidia_readings(timeout, errors), key=lambda reading: reading['pci_bus'])):
        match = next((d for d in devices if d['pci_bus'] == reading['pci_bus']), None)
        if match is None:
            match = {'device': f'cuda:{index}', 'pci_bus': reading['pci_bus'], 'vendor': 'NVIDIA',
                     'vendor_id': '0x10de', 'device_id': None, 'driver': 'nvidia',
                     'frequency_mhz': None, 'max_frequency_mhz': None}
            devices.append(match)
        match.update(reading)
        for key, value in extra_nvidia.get(reading['pci_bus'], {}).items():
            if value is not None:
                match[key] = value
        match['memory_type'] = 'Dedicada'
        match['cuda_index'] = index
    return {'devices': devices, 'sampled_at': time.time()}


def read_cuda_devices():
    """List the cards as CUDA numbers them. Runs in its own process."""
    cuda = ctypes.CDLL('libcuda.so.1')
    count = ctypes.c_int()
    if cuda.cuInit(0) or cuda.cuDeviceGetCount(ctypes.byref(count)):
        return []
    cards = []
    for index in range(count.value):
        device, bus, name = ctypes.c_int(), ctypes.create_string_buffer(32), ctypes.create_string_buffer(128)
        if (cuda.cuDeviceGet(ctypes.byref(device), index) or cuda.cuDeviceGetPCIBusId(bus, len(bus), device)
                or cuda.cuDeviceGetName(name, len(name), device)):
            continue
        cards.append({'cuda_index': index, 'pci_bus': pci_address(bus.value.decode()), 'name': name.value.decode()})
    return cards


def cuda_devices(timeout=DETECTION_TIMEOUT):
    # The driver keeps memory and device handles open, so never load it in the server.
    try:
        output = subprocess.run([sys.executable, '-m', 'hwencoderx.hardware'], capture_output=True,
                                text=True, timeout=timeout, check=True).stdout
        return json.loads(output)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def driver_devices(dev_root, proc_root):
    """Cards of the kernel driver whose device node is available here."""
    cards = []
    for folder in sorted((proc_root / 'gpus').glob('*')):
        fields = dict(line.split(':', 1) for line in (read(folder / 'information') or '').splitlines() if ':' in line)
        fields = {key.strip(): value.strip() for key, value in fields.items()}
        if (dev_root / ('nvidia' + fields.get('Device Minor', '-'))).exists():
            cards.append({'pci_bus': pci_address(folder.name), 'name': fields.get('Model') or 'NVIDIA GPU'})
    return [{**card, 'cuda_index': index} for index, card in enumerate(sorted(cards, key=lambda card: card['pci_bus']))]


def nvidia_cards(devices, dev_root=Path('/dev'), proc_root=Path('/proc/driver/nvidia')):
    """Give every usable NVIDIA card its CUDA index and PCI identity, with or without nvidia-smi."""
    nodes = sorted(dev_root.glob('nvidia[0-9]*'))
    if not nodes:
        return devices
    cards = cuda_devices()
    if not cards:
        if any('cuda_index' in device for device in devices):
            return devices
        cards = driver_devices(dev_root, proc_root)
    if not cards:
        cards = [{'cuda_index': index, 'pci_bus': None, 'name': 'NVIDIA GPU'} for index in range(len(nodes))]
    version = re.search(r'Kernel Module(?: for \S+)?\s+([0-9.]+)', read(proc_root / 'version') or '')
    result = [{key: value for key, value in device.items() if key != 'cuda_index'} for device in devices]
    for card in cards:
        match = next((d for d in result if card['pci_bus'] and d.get('pci_bus') == card['pci_bus']), None)
        if match is None:
            match = {'device': f'cuda:{card["cuda_index"]}', 'pci_bus': card['pci_bus'], 'vendor': 'NVIDIA',
                     'vendor_id': '0x10de', 'device_id': None, 'driver': 'nvidia', 'name': card['name'],
                     'driver_version': None}
            result.append(match)
        if not match.get('driver_version'):
            match.update(name=card['name'], driver_version=version.group(1) if version else None)
        match['cuda_index'] = card['cuda_index']
    return result


def snapshot():
    global _cache, _cached_at
    with _lock:
        if _cache is None or time.monotonic() - _cached_at >= 5:
            _cache = inventory()
            _cached_at = time.monotonic()
        return _cache


def scalar(text):
    if not text or 'N/A' in text or 'Not Supported' in text:
        return None
    match = re.search(r'-?\d+(?:\.\d+)?', text)
    return float(match.group()) if match else None


def nvidia_metrics():
    """NVML-backed board-wide metrics, distinct from per-job DRM measurements."""
    import xml.etree.ElementTree as ET
    try:
        result = subprocess.run(['nvidia-smi', '-q', '-x'], capture_output=True, text=True, timeout=3, check=True)
        root = ET.fromstring(result.stdout)
        metrics = {}
        for gpu in root.findall('gpu'):
            bus = pci_address(gpu.findtext('pci/pci_bus_id') or '')
            engines = {label: scalar(gpu.findtext(path)) for label, path in (
                ('GPU general', 'utilization/gpu_util'), ('Codificación', 'utilization/encoder_util'),
                ('Decodificación', 'utilization/decoder_util'))}
            metrics[bus] = {'frequency_mhz': scalar(gpu.findtext('clocks/graphics_clock')),
                            'engines': {key: value for key, value in engines.items() if value is not None},
                            'engines_scope': 'Total de la GPU · incluye otras aplicaciones'}
        return metrics
    except (OSError, subprocess.SubprocessError, ET.ParseError):
        return {}


def package_temperature(hwmon_root=Path('/sys/class/hwmon')):
    readings = []
    for chip in hwmon_root.glob('hwmon*'):
        if read(chip / 'name') != 'coretemp':
            continue
        for label in chip.glob('temp*_label'):
            if (read(label) or '').startswith('Package id'):
                value = number(label.with_name(label.name.replace('_label', '_input')), 1000)
                if value is not None and -20 <= value <= 150:
                    readings.append(value)
    # Do not associate a multi-socket host's unrelated CPU with an iGPU.
    return readings[0] if len(readings) == 1 else None


_process_previous = {}
_process_cache = []
_process_sampled_at = 0
_process_key = ()
_process_lock = threading.Lock()
_ENGINE_NAMES = {'render': 'Render/3D', 'gfx': 'Render/3D', 'compute': 'Compute', 'copy': 'Blitter',
                 'video': 'Video', 'video-enhance': 'VideoEnhance', 'enhance': 'VideoEnhance',
                 'enc': 'Codificación', 'encode': 'Codificación', 'dec': 'Decodificación', 'decode': 'Decodificación'}


def parse_fdinfo(text):
    fields = dict(line.split(':', 1) for line in text.splitlines() if ':' in line)
    fields = {key.strip(): value.strip() for key, value in fields.items()}
    if 'drm-client-id' not in fields:
        return None
    counters, capacities = {}, {}
    for key, value in fields.items():
        if key.startswith('drm-engine-capacity-'):
            capacities[key.removeprefix('drm-engine-capacity-')] = scalar(value)
        elif key.startswith('drm-engine-') and value.endswith(' ns'):
            counters[key.removeprefix('drm-engine-')] = scalar(value)
    memory = None
    for prefix in ('drm-resident-vram', 'drm-memory-vram', 'drm-resident-local', 'drm-resident-system', 'drm-total-system'):
        amounts = []
        for key, value in fields.items():
            if not re.fullmatch(re.escape(prefix) + r'\d*', key):
                continue
            amount = scalar(value)
            if amount is not None:
                amounts.append(amount / 1024 if 'KiB' in value else amount if 'MiB' in value else amount / 1024**2)
        if amounts:
            memory = sum(amounts)
            break
    return {'client': fields['drm-client-id'], 'pci_bus': fields.get('drm-pdev'),
            'counters': counters, 'capacities': capacities, 'memory_mib': memory}


def sample_processes(active, proc_root=Path('/proc')):
    """Only inspect our own FFmpeg children. Rates use kernel DRM ns counters."""
    global _process_previous, _process_cache, _process_sampled_at, _process_key
    key = tuple(sorted((p['job_id'], p['pid']) for p in active))
    with _process_lock:
        now = time.monotonic()
        if key == _process_key and now - _process_sampled_at < 1:
            return _process_cache
        results, current = [], {}
        for item in active:
            pid = item['pid']
            status = read(proc_root / str(pid) / 'status') or ''
            rss = re.search(r'^VmRSS:\s+(\d+) kB$', status, re.M)
            result = {**item, 'ram_mib': round(int(rss.group(1)) / 1024, 1) if rss else None,
                      'gpu_memory_mib': None, 'engines': {}}
            seen, memory = set(), []
            for fd in (proc_root / str(pid) / 'fdinfo').glob('*'):
                parsed = parse_fdinfo(read(fd) or '')
                if not parsed:
                    continue
                client = (parsed['pci_bus'], parsed['client'])
                if client in seen:
                    continue
                seen.add(client)
                if parsed['memory_mib'] is not None:
                    memory.append(parsed['memory_mib'])
                identity = (item['job_id'], pid, *client)
                previous = _process_previous.get(identity)
                current[identity] = (now, parsed['counters'])
                if previous and now > previous[0]:
                    for name, value in parsed['counters'].items():
                        old = previous[1].get(name)
                        if old is None or value is None or value < old:
                            continue
                        capacity = parsed['capacities'].get(name) or 1
                        percent = (value - old) / ((now - previous[0]) * 1e9 * capacity) * 100
                        label = _ENGINE_NAMES.get(name, name)
                        result['engines'][label] = round(min(100, result['engines'].get(label, 0) + percent), 1)
            if memory:
                result['gpu_memory_mib'] = round(sum(memory), 1)
            results.append(result)
        _process_previous, _process_cache = current, results
        _process_sampled_at, _process_key = now, key
        return results


_energy_previous = None


def package_power():
    """RAPL package power is CPU-package-wide, never an isolated GPU reading."""
    global _energy_previous
    candidates = (Path('/sys/class/powercap/intel-rapl:0'), Path('/sys/class/powercap/intel-rapl/intel-rapl:0'))
    for path in candidates:
        if not (read(path / 'name') or '').startswith('package-'):
            continue
        energy = number(path / 'energy_uj')
        if energy is None:
            continue
        now = time.monotonic()
        previous = _energy_previous
        _energy_previous = (now, energy)
        if previous and now > previous[0]:
            delta = energy - previous[1]
            if delta < 0:
                limit = number(path / 'max_energy_range_uj')
                if limit is None:
                    return None
                delta += limit
            return round(delta / 1e6 / (now - previous[0]), 2)
        return None
    return None


_system_lock = threading.Lock()
_system_previous = None
_system_cache = None


def memory_cgroup(root, proc_root):
    """Locate the process's memory controller for private or host cgroup namespaces."""
    for entry in (read(proc_root / 'self/cgroup') or '').splitlines():
        fields = entry.split(':', 2)
        if len(fields) != 3:
            continue
        _, controllers, path = fields
        legacy = 'memory' in controllers.split(',')
        if controllers and not legacy:
            continue
        mount = root / 'memory' if legacy else root
        current_file = 'memory.usage_in_bytes' if legacy else 'memory.current'
        relative = Path(path.lstrip('/'))
        if '..' not in relative.parts and (mount / relative / current_file).is_file():
            return mount, mount / relative, legacy
        if (mount / current_file).is_file():
            return mount, mount, legacy
    return root, root, False


def container_memory_limit_mib(root, proc_root, group=None, legacy=False):
    limits = []
    group = group or root
    while True:
        quota = number(group / ('memory.limit_in_bytes' if legacy else 'memory.max'))
        # cgroup v1 represents an unlimited quota with a page-aligned LONG_MAX.
        if quota is not None and (not legacy or quota < 2**60):
            limits.append(quota)
        if group == root:
            break
        group = group.parent
    if limits:
        return min(limits) / 1024**2
    # In a Proxmox OCI container the quota can be in a hidden parent cgroup.
    # Only use MemTotal when LXCFS supplies a container-specific /proc/meminfo.
    mounts = read(proc_root / 'self/mountinfo') or ''
    if not any(' /proc/meminfo ' in line and ' - fuse.lxcfs ' in line for line in mounts.splitlines()):
        return None
    match = re.search(r'^MemTotal:\s+(\d+) kB$', read(proc_root / 'meminfo') or '', re.M)
    return int(match[1]) / 1024 if match else None


def system_snapshot(root=Path('/sys/fs/cgroup'), proc_root=Path('/proc')):
    """CPU and memory of the application cgroup, limited to exposed readings."""
    global _system_previous, _system_cache
    with _system_lock:
        now = time.monotonic()
        if _system_cache and now - _system_cache['monotonic'] < 2:
            return _system_cache['values']
        usage = next((line.split()[1] for line in (read(root / 'cpu.stat') or '').splitlines()
                      if line.startswith('usage_usec ') and len(line.split()) == 2), None)
        limit = (read(root / 'cpu.max') or '').split()
        cores = None
        try:
            cores = int(limit[0]) / int(limit[1]) if limit and limit[0] != 'max' else None
        except (ValueError, IndexError, ZeroDivisionError):
            pass
        try:
            affinity = len(os.sched_getaffinity(0))
            cores = min(cores, affinity) if cores else affinity
        except (AttributeError, OSError):
            pass
        cpu = None
        if usage is not None:
            try:
                seconds = int(usage) / 1e6
                if _system_previous and cores and seconds >= _system_previous[1] and now > _system_previous[0]:
                    cpu = round(min(100, (seconds - _system_previous[1]) / (now - _system_previous[0]) / cores * 100), 1)
                _system_previous = (now, seconds)
            except ValueError:
                pass
        mount, group, legacy = memory_cgroup(root, proc_root)
        current = number(group / ('memory.usage_in_bytes' if legacy else 'memory.current'))
        cache_field = 'total_inactive_file ' if legacy else 'inactive_file '
        inactive_file = next((line.split()[1] for line in (read(group / 'memory.stat') or '').splitlines()
                              if line.startswith(cache_field) and len(line.split()) == 2), None)
        try:
            cache = min(current, max(0, int(inactive_file))) if current is not None else None
        except (TypeError, ValueError):
            cache = None
        used = current - cache if cache is not None else current
        values = {'cpu_percent': cpu, 'cpu_cores': cores,
                  'memory_used_mib': round(used / 1024**2, 1) if used is not None else None,
                  'memory_current_mib': round(current / 1024**2, 1) if current is not None else None,
                  'memory_cache_mib': round(cache / 1024**2, 1) if cache is not None else None,
                  'memory_limit_mib': container_memory_limit_mib(mount, proc_root, group, legacy),
                  'scope': 'Contenedor de HWEncoderX', 'sampled_at': time.time()}
        _system_cache = {'monotonic': now, 'values': values}
        return values


if __name__ == '__main__':
    print(json.dumps(read_cuda_devices()))
