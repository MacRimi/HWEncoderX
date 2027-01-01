const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const elements=new Map();const get=id=>{if(!elements.has(id))elements.set(id,{value:'',innerHTML:'',textContent:'',hidden:false,classList:{toggle(){}},addEventListener(){},focus(options){this.focusOptions=options;}});return elements.get(id);};
const sessionCache=new Map();
const context={AbortController,AbortSignal,sessionStorage:{getItem:key=>sessionCache.get(key)??null,setItem:(key,value)=>sessionCache.set(key,value),removeItem:key=>sessionCache.delete(key)},document:{getElementById:get,querySelectorAll:()=>[],addEventListener(){},hidden:false},fetch:()=>new Promise(()=>{}),setInterval(){},clearInterval(){},setTimeout(){},clearTimeout(){},console};
vm.createContext(context);vm.runInContext(fs.readFileSync('hwencoderx/static/app.js','utf8'),context);
get('metadata_mode').value='automatic';
get('metadata_mode').onchange();
assert.match(get('metadata-mode-help').textContent,/organiza los vídeos identificados/);
get('metadata_mode').value='review';
get('metadata_mode').onchange();
assert.match(get('metadata-mode-help').textContent,/Confirma la ficha en Procesados/);
assert.doesNotMatch(fs.readFileSync('hwencoderx/static/index.html','utf8'), /metadata_output|Al confirmar una ficha/);
const engine={id:'qsv',gpu_id:'pci:0000:00:02.0',device:'/dev/dri/renderD128',codecs:['hevc']};
const card={pci_bus:'0000:00:02.0',device:'/dev/dri/renderD128',vendor:'Intel',name:'UHD Graphics',driver:'i915',memory_type:'Compartida con el sistema'};
context.fixture={settings:{backend:'auto',gpu:'auto',codec:'hevc',max_parallel:2,quality:23,resolution:'original'},jobs:[],gpu:{ready:true,backends:[engine],hardware:{devices:[card]},processes:[],libplacebo:true}};
// The server reports one entry per physical card.
const slotsOf=fixture=>{
  const cards=[...(fixture.gpu.hardware?.devices||[]),...fixture.gpu.backends].map(d=>({...d,gpu_id:d.gpu_id||'pci:'+d.pci_bus}));
  return [...new Map(cards.map(d=>[d.gpu_id,d]).reverse()).values()].reverse().map(d=>{
    const job=fixture.jobs.find(j=>j.state==='running'&&j.gpu_id===d.gpu_id);
    return {gpu_id:d.gpu_id,name:d.name||d.id,vendor:d.vendor||'',state:job?'busy':'idle',job_id:job?.id||null,reason:''};
  });
};
Object.defineProperty(context.fixture,'gpu_slots',{enumerable:true,get(){return slotsOf(this);}});
function render(){vm.runInContext('state=fixture;renderGPU(state.gpu,state.settings)',context);}
render();assert.equal(get('gpu-temperature-cell').hidden,true,'Unavailable temperature must disappear');
card.package_temperature_c=52;render();assert.equal(get('gpu-temperature-cell').hidden,false);assert.equal(get('gpu-temperature-label').textContent,'Temperatura paquete CPU');assert.equal(get('gpu-temperature').textContent,'52 °C');
card.temperature_c=0;render();assert.equal(get('gpu-temperature-label').textContent,'Temperatura GPU');assert.equal(get('gpu-temperature').textContent,'0 °C','A real zero is not missing data');
console.log('GPU UI: missing temperature hidden, CPU package labeled, real zero retained — PASS');
// Both vendors hide idle utilization, even if NVIDIA reports global counters.
const nvEngine={id:'nvenc',gpu_id:'pci:0000:02:00.0',gpu_index:0,codecs:['hevc'],name:'Quadro P1000'};
const nvCard={pci_bus:'0000:02:00.0',device:'/dev/dri/renderD129',vendor:'NVIDIA',name:'Quadro P1000',driver:'nvidia',engines:{'GPU general':70,'Codificación':0,'Decodificación':0},engines_scope:'Total GPU'};
context.fixture.gpu={ready:true,backends:[nvEngine],hardware:{devices:[nvCard]},processes:[],libplacebo:true};
nvCard.power_watts=8.5;render();assert.equal(get('gpu-live-metrics').hidden,true);assert.equal(get('gpu-engines').innerHTML,'');assert.equal(get('gpu-power').textContent,'8.50 W');assert.equal(get('gpu-power-cell').hidden,false);assert.equal(get('gpu-idle-note').hidden,false);
const running={id:'file1',source:'pelicula.mkv',state:'running',progress:42.5,input_size:1000,output_size:0,settings:{codec:'hevc'},info:{codec:'h264',hdr:'SDR'},gpu_id:nvEngine.gpu_id,gpu_name:'Quadro P1000',backend:'nvenc'};
context.fixture.jobs=[running];context.fixture.gpu.processes=[{job_id:'file1',pid:12,gpu_id:nvEngine.gpu_id,backend:'nvenc',engines:{}}];nvCard.engines['Codificación']=81;
render();assert.equal(get('gpu-live-metrics').hidden,false);assert.match(get('gpu-engines').innerHTML,/81.0%/);assert.equal(get('gpu-idle-note').hidden,true);assert.match(get('gpu-model').textContent,/Quadro P1000/);assert.match(get('gpu-selector').innerHTML,/gpu-selector-status working[^>]*>.*Convirtiendo/);assert.match(get('gpu-capabilities-device').textContent,/Quadro P1000/);
const html=fs.readFileSync('hwencoderx/static/index.html','utf8');assert.doesNotMatch(html,/<details[^>]*gpu-details/);assert.ok(html.indexOf('id="gpu-selector"')<html.indexOf('id="throughput-chart"'));assert.ok(html.indexOf('id="gpu-selector"')<html.indexOf('id="performance-vitals"'));assert.ok(html.indexOf('id="performance-vitals"')<html.indexOf('id="throughput-chart"'));assert.ok(html.indexOf('id="gpu-temperature-cell"')<html.indexOf('id="performance-vitals"'));assert.doesNotMatch(html,/Última conversión|performance-last|performance-column/);assert.match(html,/id="gpu-monitor-grid"[\s\S]*?class="panel performance-panel throughput-panel"[\s\S]*?class="panel performance-panel slots-panel"/);assert.match(html,/class="gpu-capability-layout"/);
// Counters describe exactly the jobs shown in each tab; file % is actual progress.
context.fixture.paths={input:'/input',output:'/output'};context.fixture.version='4.0.0';
context.fixture.jobs.push({...running,id:'done1',state:'completed',progress:100},{...running,id:'done2',state:'completed',progress:100},{...running,id:'failed1',state:'failed'});
get('codec').options=[];vm.runInContext('state=fixture;renderState()',context);
assert.equal(get('completed-count').textContent,2);assert.equal(get('active-count').textContent,1);assert.equal(get('error-count').textContent,1);
assert.equal(get('rule-count').textContent,0);assert.match(get('queue-routing-summary').textContent,/Perfil predeterminado/);
context.fixture.routing={fallback:'skip',rules:[{id:'one',name:'Activa',enabled:true,settings:{...context.fixture.settings}},{id:'two',name:'Inactiva',enabled:false,settings:{...context.fixture.settings}}]};
vm.runInContext('renderState()',context);assert.equal(get('rule-count').textContent,1);assert.equal(get('queue-routing-summary').textContent,'Primera coincidencia por archivo · Resto: omitir archivo');
delete context.fixture.routing;vm.runInContext('renderState()',context);
assert.equal(get('catalog-settings').hidden,false);
assert.equal(get('test-providers').hidden,true);
context.fixture.catalog_configured=true;
vm.runInContext('renderProviderStatus()',context);
assert.equal(get('catalog-settings').hidden,true);
assert.equal(get('test-providers').hidden,false);
delete context.fixture.catalog_configured;
assert.match(get('jobs').innerHTML,/Progreso del archivo/);assert.match(get('jobs').innerHTML,/42,5%/);assert.match(get('jobs').innerHTML,/<progress max="100" value="42.5"/);
context.analysisFixture={...running,progress:0,detail:'Analizando tamaño real de vídeo y pistas…',analysis:{phase:'input',percent:42.5,bytes_read:425000000,total_bytes:1000000000}};
const phaseMarkup=vm.runInContext('jobProgress(analysisFixture)',context);
assert.match(phaseMarkup,/Análisis previo/);assert.match(phaseMarkup,/42,5%/);assert.match(phaseMarkup,/<progress max="100" value="42.5"/);
assert.doesNotMatch(phaseMarkup,/Progreso del archivo/);
delete context.analysisFixture.analysis;
const legacyPhase=vm.runInContext('jobProgress(analysisFixture)',context);
assert.match(legacyPhase,/indeterminate/);assert.match(legacyPhase,/En curso/);assert.doesNotMatch(legacyPhase,/0,0%/);
context.analysisFixture.detail='Extrayendo metadatos Dolby Vision / HDR10+ originales…';
assert.match(vm.runInContext('jobProgress(analysisFixture)',context),/Metadatos HDR/);
console.log('Queue UI: idle GPU charts hidden, live readings integrated, all counters and file progress — PASS');
// Processed library separates samples and escapes catalogue/source strings.
context.libraryFixture={summary:{count:1,reduction_bytes:600,output_bytes:400},items:[{id:'a'.repeat(32),kind:'full',source:'Film.mkv',metadata:{title:'Film <script>',year:2020,media_type:'movie'},metadata_status:'unmatched',available:true,info:{codec:'h264',hdr:'SDR'},settings:{codec:'hevc'},input_size:1000,output_size:400,reduction:600,reduction_percent:60,versions:[]},{id:'b'.repeat(32),kind:'sample',source:'Sample.mkv',metadata:{title:'Sample',media_type:'movie'},metadata_status:'unmatched',available:true,info:{codec:'hevc',hdr:'HDR10'},settings:{codec:'hevc'},input_size:500000,output_size:200,reduction:null,versions:[]}]};
get('library-kind').value='all';get('library-search').value='';
vm.runInContext('libraryData=libraryFixture;renderLibrary()',context);
assert.match(get('library-items').innerHTML,/Film &lt;script&gt;/);assert.doesNotMatch(get('library-items').innerHTML,/>Sample</);assert.match(get('library-summary').innerHTML,/no se ha liberado espacio/);
get('library-kind').value='sample';vm.runInContext('renderLibrary()',context);assert.doesNotMatch(get('library-items').innerHTML,/>Sample</);assert.doesNotMatch(html,/<option value="sample">Muestras de prueba/);get('library-kind').value='all';
get('quality_mode').value='balanced';vm.runInContext('syncQuality()',context);assert.equal(get('manual-quality').hidden,true);get('quality_mode').value='manual';vm.runInContext('syncQuality()',context);assert.equal(get('manual-quality').hidden,false);
console.log('Library UI: separate samples, escaped titles, honest space labels, manual quality disclosure — PASS');
context.libraryFixture.items[0].versions=[{...context.libraryFixture.items[0],id:'c'.repeat(32),output_size:1400,info:{...context.libraryFixture.items[0].info,performance:{encode_seconds:60,average_fps:120,frames:7200}},versions:[]}];
get('library-dialog').showModal=function(){this.open=true;};
vm.runInContext('libraryData=libraryFixture;openLibrary("a".repeat(32))',context);
assert.match(get('library-detail').innerHTML,/Versiones conservadas \(2\)/);
assert.match(get('library-detail').innerHTML,/data-version="cccccccccccccccccccccccccccccccc"/);
vm.runInContext('openLibrary("c".repeat(32))',context);
assert.equal(get('library-dialog').open,true);
assert.equal(get('library-info-panel').hidden,false);
assert.equal(get('library-process-panel').hidden,true);
assert.equal(get('library-trailer').hidden,true);
context.libraryFixture.items[0].versions[0].metadata={...context.libraryFixture.items[0].metadata,trailer_url:"https://www.youtube.com/watch?v=abcdefghijk"};
vm.runInContext('openLibrary("c".repeat(32))',context);
assert.equal(get('library-trailer').hidden,false);
assert.equal(get('library-trailer').href,"https://www.youtube.com/watch?v=abcdefghijk");
assert.doesNotMatch(get('library-metadata').innerHTML,/Ver tráiler/);
context.libraryFixture.items[0].versions[0].metadata={...context.libraryFixture.items[0].versions[0].metadata,cast:[{name:"Actor <uno>",role:"Character",profile_path:"/actor.jpg"}],original_language:"es",country_codes:["ES"],premiered:"2020-06-01",vote_count:100,rating:7.5,plot:"Synopsis"};
vm.runInContext('openLibrary("c".repeat(32))',context);
assert.match(get('library-metadata').innerHTML,/library-cast-card/);
const audioCopy = context.libraryFixture.items[0].versions[0];
const previous = {settings:audioCopy.settings,resolved:audioCopy.resolved};
audioCopy.settings = {...audioCopy.settings, operation:"recompress", perceptual:true};
audioCopy.resolved = {video_processing:"copy",perceptual_audio_only:true,label:"Copia directa"};
vm.runInContext('openLibrary("c".repeat(32))',context);
assert.match(get('library-detail').innerHTML,/Copia verificada/);
assert.match(get('library-detail').innerHTML,/Se conservó el vídeo original y se filtró el audio/);
assert.doesNotMatch(get('library-detail').innerHTML,/Recompresión verificada/);
Object.assign(audioCopy,previous);
vm.runInContext('openLibrary("c".repeat(32))',context);
assert.match(get('library-metadata').innerHTML,/\/cast\/0/);
assert.match(get('library-metadata').innerHTML,/Actor &lt;uno&gt;/);
assert.match(get('library-metadata').innerHTML,/España/);
assert.match(get('library-metadata').innerHTML,/Sinopsis/);
vm.runInContext('setLibraryTab("process")',context);
assert.equal(get('library-process-panel').hidden,false);
assert.equal(get('library-info-panel').hidden,true);
const missedTarget = vm.runInContext('verifiedLimitText({resolved:{compression_limit:{verified:false,actual_bitrate:8500000,max_bitrate:7500000}}})',context);
assert.match(missedTarget,/Objetivo no alcanzado · 8,5 de 7,5 Mbps/);
assert.match(get('library-detail').innerHTML,/Objetivo de compresión<\/dt><dd>Desactivado/);assert.match(get('library-detail').innerHTML,/Rendimiento de codificación/);assert.match(get('library-detail').innerHTML,/120 FPS/);
assert.match(get('library-detail').innerHTML,/Ahorro por tipo de pista/);
assert.match(get('library-detail').innerHTML,/Sin datos registrados/);
assert.equal((get('library-detail').innerHTML.match(/data-library-preview=/g)||[]).length,1);
assert.match(get('library-detail').innerHTML,/class="result-actions".*Descargar archivo.*Procesar nuevamente.*Probar ajustes/);
context.seriesFixture={summary:{count:3},items:[
  ...[1,2,3].map((n)=>({...context.libraryFixture.items[0],id:String(n).repeat(32),metadata:{
    title:"Serie",year:2020,media_type:"tv",category:"tv",season:n===3?2:1,episode:n,episode_title:"Capítulo "+n},versions:[]}))
]};
vm.runInContext('libraryData=seriesFixture;renderLibrary()',context);
assert.equal((get('library-items').innerHTML.match(/data-library-series=/g)||[]).length,1);
assert.match(get('library-items').innerHTML,/2 temporadas · 3 episodios/);
vm.runInContext('librarySeriesKey=seriesKey(seriesFixture.items[0]);renderLibrary()',context);
assert.match(get('library-items').innerHTML,/Temporada 1/);
assert.match(get('library-items').innerHTML,/Temporada 2/);
assert.equal((get('library-items').innerHTML.match(/data-library-season=/g)||[]).length,2);
assert.match(get('library-items').innerHTML,/2 episodios/);
assert.doesNotMatch(get('library-items').innerHTML,/Capítulo 1|Capítulo 3/);
vm.runInContext('librarySeason=2;renderLibrary()',context);
assert.match(get('library-items').innerHTML,/Capítulo 3/);
assert.doesNotMatch(get('library-items').innerHTML,/Capítulo 1/);
assert.match(get('library-items').innerHTML,/Volver a temporadas/);
Object.assign(context.seriesFixture.items[2],{artwork:"/series-poster.jpg",has_poster:true,still:"/episode-still.jpg"});
vm.runInContext('renderLibrary();renderLibraryMetadata(seriesFixture.items[2])',context);
assert.match(get('library-items').innerHTML,/src="\/episode-still.jpg"/);
assert.match(get('library-metadata').innerHTML,/library-info-artwork episode/);
assert.match(get('library-metadata').innerHTML,/src="\/episode-still.jpg"/);
assert.doesNotMatch(get('library-metadata').innerHTML,/series-poster.jpg/);
context.seriesFixture.items[2].still=null;
vm.runInContext('renderLibraryMetadata(seriesFixture.items[2])',context);
assert.match(get('library-metadata').innerHTML,/src="\/series-poster.jpg"/);
assert.doesNotMatch(get('library-metadata').innerHTML,/library-info-artwork episode/);
vm.runInContext('librarySeriesKey=null;librarySeason=null;libraryData=libraryFixture;renderLibrary()',context);
console.log('Library series hierarchy and metadata/process tabs — PASS');
console.log('Library versions: retained outputs can be opened independently — PASS');
context.fixture.library_summary={reduction_bytes:-5000000};vm.runInContext('state=fixture;renderState()',context);assert.equal(get('stat-saved-label').textContent,'Incremento neto');
context.libraryFixture.summary.reduction_bytes=-5000000;vm.runInContext('libraryData=libraryFixture;renderLibrary()',context);assert.match(get('library-summary').innerHTML,/INCREMENTO NETO/);
console.log('Net reduction: growing files are subtracted and labeled as an increase — PASS');
get('color').options=[{value:'preserve'},{value:'sdr'},{value:'hdr10'}];get('resolution').value='1080';get('color').value='preserve';vm.runInContext('syncColor()',context);assert.equal(get('color').value,'sdr');assert.equal(get('color').options[0].disabled,true);assert.equal(get('color').options[1].disabled,false);assert.match(get('color-help').textContent,/Resolución modificada/);
context.fixture.gpu.backends[0].hdr_static_metadata=true;context.fixture.gpu.backends[0].pixel_formats={hevc:['nv12','p010le']};get('codec').value='hevc';get('resolution').value='original';vm.runInContext('syncColor()',context);assert.equal(get('color').options[0].disabled,false);assert.equal(get('color').options[2].disabled,false);
console.log('Output UI: resolution changes select SDR and disable preservation; original restores available choices — PASS');

// Capabilities follow results per device; a newer NVIDIA route can enable HDR/AV1.
const chooseGpus=(...ids)=>{get('gpu_mode').value=ids.length?'choose':'auto';context.chosen=ids;vm.runInContext('chosenGpus=new Set(chosen)',context);};
const limitedNV={...nvEngine,codecs:['hevc','h264'],pixel_formats:{hevc:['nv12','p010le']},hdr_static_metadata:false,checks:{hdr_static:{state:'failed',reason:'El motor instalado pierde metadatos HDR estáticos.'}}};
const verifiedIntel={...engine,hdr_enabled:true,codecs:['hevc','h264'],pixel_formats:{hevc:['nv12','p010le']},hdr_static_metadata:true,checks:{hdr_static:{state:'supported',reason:'HDR verificado'}}};
const verifiedNewNV={...limitedNV,gpu_id:'pci:0000:03:00.0',codecs:['hevc','h264','av1'],pixel_formats:{hevc:['nv12','p010le'],av1:['nv12','p010le']},hdr_static_metadata:true,checks:{hdr_static:{state:'supported',reason:'HDR verificado'}}};
context.fixture.gpu.backends=[limitedNV,verifiedIntel,verifiedNewNV];
get('codec').options=[{value:'hevc'},{value:'h264'},{value:'av1'}];get('bit_depth').options=[{value:'auto'},{value:'8'},{value:'10'}];get('codec').value='hevc';get('backend').value='auto';chooseGpus(limitedNV.gpu_id);
vm.runInContext('state=fixture;syncCapabilities()',context);assert.equal(get('codec').options[2].disabled,true);assert.equal(get('bit_depth').options[2].disabled,false);assert.equal(get('color').options[0].disabled,true);assert.match(get('output-capability-note').textContent,/metadatos HDR/);assert.equal(get('tone_mapping').disabled,true);assert.match(get('color').options[1].textContent,/Solo fuentes SDR/);
chooseGpus(verifiedIntel.gpu_id);vm.runInContext('syncCapabilities()',context);assert.equal(get('color').options[0].disabled,false);assert.equal(get('codec').options[2].disabled,true);assert.equal(get('tone_mapping').disabled,false);
chooseGpus(verifiedNewNV.gpu_id);vm.runInContext('syncCapabilities()',context);assert.equal(get('color').options[0].disabled,false);assert.equal(get('codec').options[2].disabled,false);
chooseGpus();vm.runInContext('syncCapabilities()',context);assert.equal(get('color').options[0].disabled,false);
console.log('Per-GPU UI: codec/depth/HDR options follow selected device results, including a validated modern NVIDIA — PASS');
// Audio and subtitle filtering are independently opt-in.
vm.runInContext('initTrackRules({})', context);
assert.equal(get('audio_mode').value, 'all');
assert.equal(get('subtitle_mode').value, 'all');
assert.equal(get('audio-language-fields').hidden, true);
assert.equal(get('subtitle-language-fields').hidden, true);
get('audio_mode').value = 'languages';
vm.runInContext('syncTrackRules()', context);
assert.equal(get('audio-language-fields').hidden, false);
assert.equal(get('subtitle-language-fields').hidden, true);
assert.throws(() => vm.runInContext('trackRuleValues()', context), /Selecciona al menos un idioma/);
context.document.querySelectorAll = selector => selector === '[data-track-kind="audio"]:checked' ? [{value:'spa'}] : [];
const trackSettings = vm.runInContext('trackRuleValues()', context);
assert.equal(trackSettings.audio_mode, 'languages');
assert.equal(trackSettings.audio_languages[0], 'spa');
assert.equal(trackSettings.subtitle_mode, 'all');
console.log('Track UI: no processing by default, independent language selection and required audio languages — PASS');
// Real metrics use physical-GPU slots and distinguish missing FPS from 0.
context.fixture.gpu={ready:true,backends:[nvEngine,engine],hardware:{devices:[nvCard,card]},processes:[]};
context.fixture.settings={...context.fixture.settings,backend:'auto',gpu:'auto',codec:'hevc',max_parallel:2,color:'sdr'};
context.fixture.jobs=[{...running,state:'running',gpu_id:nvEngine.gpu_id}];
context.fixture.performance={sampled_at:100,live:[],system:{cpu_percent:0,memory_used_mib:128,memory_limit_mib:2048}};
vm.runInContext('state=fixture; performanceHistory=[];renderPerformance(state)',context);
assert.match(get('throughput-kpis').innerHTML,/—/);
context.fixture.performance.live=[{job_id:running.id,gpu_id:nvEngine.gpu_id,fps:120,speed:5}];context.fixture.performance.sampled_at=103;
vm.runInContext('renderPerformance(state)',context);assert.match(get('throughput-kpis').innerHTML,/120/);assert.equal(get('performance-slot-count').textContent,'1 / 2 plazas activas');assert.match(get('activity-gpu-state').textContent,/^2 GPU disponibles · 1 en uso$/);assert.match(get('throughput-chart').innerHTML,/polyline|circle/);
assert.match(get('activity-gpu-devices').innerHTML,/Quadro P1000/);
assert.match(get('activity-gpu-devices').innerHTML,/UHD Graphics/);
assert.equal((get('activity-gpu-devices').innerHTML.match(/activity-gpu-device working/g)||[]).length,1);
assert.match(get('activity-gpu-devices').innerHTML,/120 FPS/);
get('view-gpu').hidden=true;context.fixture.jobs=[{...running,gpu_id:null,backend:'copy'}];context.fixture.performance.live=[];context.fixture.performance.sampled_at=106;vm.runInContext('renderPerformance(state)',context);assert.match(get('activity-gpu-state').textContent,/ · 0 en uso$/);
assert.doesNotMatch(get('activity-gpu-devices').innerHTML,/activity-gpu-device working/);
context.fixture.jobs=[];vm.runInContext('renderPerformance(state)',context);
assert.ok(html.indexOf('activity-gpu-devices')<html.indexOf('stats-grid'));
assert.ok(html.indexOf('activity-automation')<html.indexOf('stats-grid'));
assert.match(html,/data-view="profile">[\s\S]*?id="rule-count" class="count"/);
assert.doesNotMatch(html,/stat-rules|stat-link/);
assert.doesNotMatch(html,/server-avatar|profile-quick/);
assert.doesNotMatch(html,/class="page-heading/);
assert.equal((html.match(/<h1\b/g)||[]).length,1);
const topbar=html.match(/<header class="topbar">[\s\S]*?<\/header>/)[0];
const languagePicker=topbar.match(/<div class="language-picker">[\s\S]*?<\/div>\s*<\/div>/)[0];
assert.match(languagePicker,/id="language-select"[^>]*aria-haspopup="menu"/);
assert.match(languagePicker,/id="language-menu" role="menu"[^>]*hidden/);
assert.equal(languagePicker.match(/role="menuitemradio"/g).length,8);
assert.equal(languagePicker.match(/aria-checked="true"/g).length,1);
assert.doesNotMatch(topbar.replace(languagePicker,''),/<button\b|id="(?:refresh-files|refresh-library|performance-live|performance-pause)"/);
assert.match(html,/<a class="brand"[^>]*data-i18n-ignore/);
assert.match(html,/<div class="file-controls">[\s\S]*?id="refresh-files"/);
assert.match(html,/<div class="library-toolbar">[\s\S]*?id="refresh-library"/);
assert.match(html,/<section class="panel performance-panel resource-panel">[\s\S]*?id="performance-pause"/);
// Missing time is rendered at the axis with a separate dashed path. Real
// values stay in their own segments, and complete histories need no baseline.
const chartWithHistory=history=>{
  context.graphFixture=history;
  return vm.runInContext('performanceHistory=graphFixture;lineChart([{color:"chart-total",value:p=>p.total}])',context);
};
assert.match(chartWithHistory([]),/class="chart-missing" d="M 42 151 H 790"/);
const gapChart=chartWithHistory([{t:0,total:25},{t:2500,total:30},{t:300000,total:40}]);
assert.match(gapChart,/class="chart-missing" d="M 48\.233333333333334 151 H 790"/);
assert.match(gapChart,/class="chart-total" points=/);
assert.match(gapChart,/<circle class="chart-total"/);
const fullChart=chartWithHistory(Array.from({length:121},(_,i)=>({t:i*2500,total:0})));
assert.doesNotMatch(fullChart,/class="chart-missing"/);
vm.runInContext('performanceHistory=[]',context);
console.log('Performance UI: per-device capacity, real/missing FPS, idle status and missing history baseline — PASS');

assert.doesNotMatch(get("performance-vitals").innerHTML,/NVIDIA|Intel/);assert.match(get("gpu-resource-groups").innerHTML,/NVIDIA/);assert.match(get("gpu-resource-groups").innerHTML,/<small>Compartida<\/small>/);

// Consistent GPU and memory gauges use global or job-scoped readings without inventing percentages.
get('view-gpu').hidden=false;
card.frequency_mhz=850;card.max_frequency_mhz=1200;delete card.temperature_c;card.package_temperature_c=62;
nvCard.utilization_percent=0;nvCard.memory_total_mib=4096;nvCard.memory_used_mib=2;
const amdCard={pci_bus:'0000:03:00.0',vendor:'AMD',name:'Radeon',utilization_percent:24,memory_total_mib:8192,memory_used_mib:2048,gtt_total_mib:14906,gtt_used_mib:4926};
context.fixture.gpu.hardware.devices.push(amdCard);
vm.runInContext('renderPerformance(state)',context);
let resourceMarkup=get('gpu-resource-groups').innerHTML;
assert.equal((resourceMarkup.match(/<b>RAM compartida \(GTT\)<\/b>/g)||[]).length,1);
assert.match(resourceMarkup, /33%/);
assert.equal((resourceMarkup.match(/<b>Memoria GPU<\/b>/g)||[]).length,3);assert.match(resourceMarkup,/0<span class="vital-unit">MiB/);assert.match(resourceMarkup,/<small>Motor de vídeo<\/small>/);assert.match(resourceMarkup,/<small>Compartida<\/small>/);assert.match(resourceMarkup,/24%/);assert.match(resourceMarkup,/25%/);
context.fixture.jobs=[{...running,gpu_id:engine.gpu_id}];context.fixture.gpu.processes=[{job_id:running.id,gpu_id:engine.gpu_id,engines:{Video:18,'Render/3D':83.3},gpu_memory_mib:46.4}];
vm.runInContext('renderPerformance(state)',context);resourceMarkup=get('gpu-resource-groups').innerHTML;
assert.match(resourceMarkup,/18%/);assert.match(resourceMarkup,/46,4<span class="vital-unit">MiB/);assert.doesNotMatch(resourceMarkup,/83%/);
context.fixture.gpu.processes=[];vm.runInContext('renderPerformance(state)',context);resourceMarkup=get('gpu-resource-groups').innerHTML;assert.match(resourceMarkup,/<strong>—<\/strong>/);
context.fixture.jobs=[];
console.log('Resource UI: uniform GPU/memory readings, scoped Intel counters, AMD and NVIDIA global values — PASS');

// A single operational GPU shows a job slot and hides the parallel capacity chart.
context.fixture.gpu.backends=[engine];context.fixture.gpu.hardware.devices=[card];vm.runInContext('renderPerformance(state)',context);
assert.equal(get('processing-title').textContent,'Procesamiento GPU');assert.equal(get('slots-chart').hidden,true);assert.equal(get('slots-legend').hidden,true);assert.match(get('performance-slots').innerHTML,/UHD Graphics/);
context.fixture.gpu.backends=[engine,nvEngine];context.fixture.gpu.hardware.devices=[card,nvCard];vm.runInContext('renderPerformance(state)',context);
assert.equal(get('processing-title').textContent,'Procesamiento paralelo');assert.equal(get('slots-chart').hidden,false);assert.equal(get('slots-legend').hidden,false);
console.log('Parallel UI: single device adapts, multiple devices restore chart — PASS');

// Accessible help opens the native dialog and explains the failed test status.
get('gpu-help-dialog').showModal=function(){this.open=true;};get('gpu-help-dialog').close=function(){this.open=false;};
get('gpu-capabilities-help').onclick();assert.equal(get('gpu-help-dialog').open,true);get('close-gpu-help').onclick();assert.equal(get('gpu-help-dialog').open,false);
assert.match(html,/aria-controls="gpu-help-dialog"/);assert.match(html,/Prueba fallida/);assert.match(html,/Significado de los resultados/);
context.fixture.gpu={ready:true,backends:[limitedNV],hardware:{devices:[nvCard]},processes:[]};render();assert.match(get('gpu-features').innerHTML,/Prueba fallida/);assert.doesNotMatch(get('gpu-features').innerHTML,/Ruta no válida/);
console.log('GPU help: accessible dialog and clear failed validation label — PASS');

// Actual reported steps drive the modal progress rather than a timer estimate.
context.probeFixture={state:'running',total:3,completed:1,steps:[{id:'a',device:'Intel',backend:'QSV',label:'HEVC · 8 bits',state:'supported',reason:'OK'},{id:'b',device:'Intel',backend:'QSV',label:'HEVC · 10 bits',state:'running'}]};
vm.runInContext('renderGPUCheck(probeFixture)',context);assert.equal(get('gpu-check-progress').value,1);assert.equal(get('gpu-check-progress').max,3);assert.match(get('gpu-check-current').textContent,/HEVC · 10 bits/);assert.match(get('gpu-check-results').innerHTML,/Comprobando…/);
context.probeFixture.state='completed';context.probeFixture.completed=3;context.probeFixture.ready=true;context.probeFixture.device_count=1;context.probeFixture.steps[1].state='failed';vm.runInContext('renderGPUCheck(probeFixture)',context);assert.equal(get('gpu-check-progress').value,3);assert.match(get('gpu-check-status').textContent,/1 GPU operativa/);assert.match(get('gpu-check-results').innerHTML,/Prueba fallida/);assert.match(html,/id="gpu-check-dialog"/);
console.log('GPU check UI: current step, real progress and final outcomes — PASS');

// Completed history renders a bounded page and keeps the total independent of the visible entries.
context.historyPage={items:Array.from({length:10},(_,i)=>({...running,id:`record${i}`,source:`completed-${i}.mkv`,state:'completed',progress:100})),page:2,page_size:10,total:39,pages:4};
context.historyPage.items[0].artwork="/api/library/record0/cached-artwork?v=123";context.historyPage.items[1].kind="sample";
context.fixture.job_counts={completed:39};context.fixture.jobs=context.historyPage.items;
vm.runInContext('state=fixture;filter="completed";jobPages.completed=historyPage;jobsLoading=false;jobsFetching=false;renderState()',context);
assert.equal((get('jobs').innerHTML.match(/class="file-row completed-job/g)||[]).length,10);assert.equal(get('completed-count').textContent,39);assert.equal(get('jobs-range').textContent,'11–20 de 39');assert.equal(get('jobs-next').disabled,false);assert.equal(get('jobs-previous').disabled,false);
assert.match(get('jobs').innerHTML,/data-open-library="record0"/);assert.match(get('jobs').innerHTML,/cached-artwork\?v=123/);
assert.doesNotMatch(get('jobs').innerHTML,/Ver resultado en Procesados|data-open-library="record1"/);
assert.match(get('jobs').innerHTML,/completed-sample/);
context.historyModalGroup=context.libraryFixture.items[0];
vm.runInContext('libraryData={items:[],summary:{}};currentView="activity";openLibrary("c".repeat(32),null,"process",historyModalGroup)',context);
assert.equal(vm.runInContext('libraryJob.id',context),'c'.repeat(32));assert.equal(vm.runInContext('currentView',context),'activity');assert.equal(get('library-process-panel').hidden,false);
context.historyPage.page=4;context.historyPage.items=context.historyPage.items.slice(0,9);vm.runInContext('renderJobs()',context);assert.equal(get('jobs-range').textContent,'31–39 de 39');assert.equal(get('jobs-next').disabled,true);
context.incidentPage={items:Array.from({length:10},(_,i)=>({...running,id:`incident${i}`,source:`incident-${i}.mkv`,state:i%2?'failed':'cancelled',detail:`Error & diagnóstico ${i}`,finished:2000})),page:2,page_size:10,total:37,pages:4};
context.incidentPage.items[1].detail="FFmpeg: fallo de GPU\nDetalle adicional de diagnóstico";
context.fixture.job_counts={completed:39,failed:20,cancelled:17,skipped:23,queued:14,running:1};
vm.runInContext('filter="failed";jobPages.failed=incidentPage;jobsLoading=false;jobsFetching=false;renderJobs()',context);
assert.equal((get('jobs').innerHTML.match(/class="job job-event"/g)||[]).length,10);
assert.match(get('jobs').innerHTML,/Error &amp; diagnóstico 0/);assert.match(get('jobs').innerHTML,/<div class="job-event-status">.*data-job-detail="job-event-detail-incident1".*>Ver detalle<\/button>/);assert.match(get('jobs').innerHTML,/Detalle adicional de diagnóstico/);assert.doesNotMatch(get('jobs').innerHTML,/data-action="retry"|Reintentar con el perfil actual/);
assert.equal(get('jobs-range').textContent,'11–20 de 37');assert.equal(get('jobs-pagination').hidden,false);
const incidentToggle={dataset:{jobDetail:'job-event-detail-incident1'},textContent:'Ver detalle',setAttribute(key,value){this[key]=value;}};
get('job-event-detail-incident1').hidden=true;
get('jobs').onclick({target:{closest(selector){return selector==='[data-job-detail]'?incidentToggle:null;}}});
assert.equal(get('job-event-detail-incident1').hidden,false);assert.equal(incidentToggle['aria-expanded'],'true');assert.equal(incidentToggle.textContent,'Ocultar detalle');
get('jobs').onclick({target:{closest(selector){return selector==='[data-job-detail]'?incidentToggle:null;}}});
assert.equal(get('job-event-detail-incident1').hidden,true);assert.equal(incidentToggle['aria-expanded'],'false');
context.skippedPage={...context.incidentPage,items:context.incidentPage.items.map(j=>({...j,state:'skipped'})),total:23,pages:3};
vm.runInContext('filter="skipped";jobPages.skipped=skippedPage;renderJobs()',context);assert.equal(get('jobs-range').textContent,'11–20 de 23');assert.match(get('jobs').innerHTML,/Omitido/);
context.activePage={...context.incidentPage,items:[running,...context.incidentPage.items.slice(1).map(j=>({...j,state:'queued'}))],page:1,total:15,pages:2};
vm.runInContext('filter="active";jobPages.active=activePage;renderJobs()',context);assert.equal(get('jobs-range').textContent,'1–10 de 15');assert.equal(get('jobs-pagination').hidden,false);assert.match(get('jobs').innerHTML,/data-action="cancel"/);
vm.runInContext('delete jobPages.active;renderJobs()',context);assert.equal(get('jobs-pagination').hidden,true);
context.fixture.job_counts={completed:39};
console.log('Job tabs UI: paged history, incidents, skipped, active progress and navigation — PASS');

// Selecting a GPU for inspection is separate from selecting it for the conversion profile.
context.fixture.gpu={ready:true,backends:[nvEngine,engine],hardware:{devices:[nvCard,card]},processes:[]};context.fixture.settings={...context.fixture.settings,gpu:engine.gpu_id,backend:'auto',codec:'hevc',color:'sdr'};context.fixture.jobs=[];get('view-gpu').hidden=false;
vm.runInContext('state=fixture;selectedGpuId=fixture.gpu.backends[0].gpu_id;renderGPU(state.gpu,state.settings)',context);
assert.equal(get('gpu-status').textContent,'Fuera del perfil');assert.match(get('gpu-profile-warning').textContent,/Los perfiles activos solo usan UHD Graphics\. /);assert.match(get('gpu-identity-meta').textContent,/Codificación por hardware verificada/);assert.match(get('gpu-device-details').textContent,/renderD129/);
context.fixture.performance={sampled_at:500,live:[],system:{cpu_percent:50,memory_used_mib:344,memory_limit_mib:2048,memory_cache_mib:1700}};
nvCard.utilization_percent=24;vm.runInContext('performanceHistory=[];renderPerformance(state)',context);
assert.match(get('resources-legend').innerHTML,/Quadro P1000/);assert.match(get('resources-legend').innerHTML,/UHD Graphics/);assert.match(get('resources-legend').innerHTML,/CPU/);assert.match(get('resources-chart').innerHTML,/chart-gpu-1|chart-gpu-2/);assert.match(get('resource-system-note').textContent,/sin caché/);
assert.match(get('performance-vitals').innerHTML, /344<span class="vital-unit">MiB/);
assert.match(get('performance-vitals').innerHTML, /RAM asignada: 2 GiB/);
for (const [used, reading, unit] of [[512, '512', 'MiB'], [1536, '1,5', 'GiB'], [0, '0', 'MiB']]) {
  context.fixture.performance.system = {memory_used_mib: used, memory_limit_mib: null};
  vm.runInContext('renderPerformance(state)', context);
  assert.match(get('performance-vitals').innerHTML, /RAM asignada: —/);
  assert.ok(get('performance-vitals').innerHTML.includes(`<strong>${reading}<span class="vital-unit">${unit}</span></strong>`));
}
console.log('Resource history: actual GPU series and profile exclusion explained — PASS');

// Older running jobs with copied, sparse subtitles estimate progress from video FPS.
context.progressFixture={jobs:[{...running,progress:.46315,info:{duration:8834.056,fps:23.976},settings:{codec:'hevc'}}],performance:{live:[{job_id:running.id,frames:3717,fps:21.12,speed:.232}]}};
const normalized=vm.runInContext('videoDisplayState(progressFixture)',context);assert.ok(normalized.jobs[0].progress>1.7);assert.ok(normalized.jobs[0].progress_estimated);assert.ok(normalized.performance.live[0].speed>.87);assert.ok(normalized.performance.live[0].speed_estimated);
context.progressFixture.performance.live[0].video_seconds=145.8;const exact=vm.runInContext('videoDisplayState(progressFixture)',context);assert.equal(exact.jobs[0].progress,.46315);assert.equal(exact.performance.live[0].speed,.232);
console.log('Video progress: sparse subtitle fallback and authoritative video PTS — PASS');
get("resolution").value="1080";
get("scale_mode").options=[{value:"auto"},{value:"fast"},{value:"quality"},{value:"restore"}];
context.fixture.gpu.backends=[{...nvEngine,scale_modes:["fast","quality"]}];
chooseGpus(nvEngine.gpu_id);get("backend").value="auto";get("codec").value="hevc";
vm.runInContext("state=fixture;syncScaling()",context);
assert.equal(get("scale_mode").options[2].disabled,false);
assert.equal(get("scale_mode").options[3].disabled,true);
get("resolution").value="original";
vm.runInContext("syncScaling()",context);
assert.equal(get("scale_mode").disabled,true);
console.log("Scaling UI: modes are enabled from verified GPU capabilities — PASS");
get('operation').value='copy';vm.runInContext('syncOperation();syncQuality()',context);
assert.equal(get('conversion-codec').hidden,true);assert.equal(get('conversion-geometry').hidden,true);
assert.equal(get('encoding-quality').hidden,true);assert.equal(get('profile-color-column').hidden,true);
get('operation').value='recompress';get('quality_mode').value='quality';get('limit_mode').value='size_target';
vm.runInContext('syncOperation();syncQuality()',context);
assert.equal(get('encoding-quality').hidden,false);assert.equal(get('recompress-preservation').hidden,false);
assert.equal(get('conversion-color-panel').hidden,true);assert.equal(get('size-target-field').hidden,false);
assert.equal(get('manual-quality').hidden,true);
get('operation').value='convert';get('quality_mode').value='manual';get('limit_mode').value='bitrate_percent';
vm.runInContext('syncOperation();syncQuality()',context);
assert.equal(get('conversion-codec').hidden,false);assert.equal(get('conversion-color-panel').hidden,false);
assert.equal(get('bitrate-percent-field').hidden,false);assert.equal(get('size-target-field').hidden,true);
assert.equal(get('manual-quality').hidden,false);assert.equal(get('quality').disabled,false);
assert.equal(get('bitrate_reduction').disabled,false);
for (const operation of ['convert','recompress']) {
  get('operation').value=operation;
  for (const mode of ['balanced','quality','compression','manual','bitrate_percent','bitrate_target','size_target']) {
    get('quality_mode').value='balanced';get('limit_mode').value=mode;
    vm.runInContext('syncOperation();syncQuality()',context);
  }
}
get('operation').value='copy';get('quality_mode').value='balanced';get('limit_mode').value='size_target';vm.runInContext('syncOperation();syncQuality()',context);
assert.match(get('operation-help').textContent,/sin recodificar/);
assert.doesNotMatch(html,/Ahorro mínimo al eliminar pistas/);
assert.doesNotMatch(html,/Bitrate de vídeo mínimo/);
assert.equal(vm.runInContext('profileLimit({quality_mode:"size_target"})',context),'size_target');
assert.equal(vm.runInContext('qualityChoice({quality_mode:"size_target"})',context),'balanced');
assert.equal(vm.runInContext('supportsLimit({bitrate_formats:{hevc:["nv12"]}},"hevc","10")',context),false);
assert.equal(vm.runInContext('supportsLimit({bitrate_formats:{hevc:["nv12","p010le"]}},"hevc","10")',context),true);
assert.equal(vm.runInContext('supportsCappedQuality({capped_quality_formats:{hevc:["nv12"]}},"hevc","10")',context),false);
assert.equal(vm.runInContext('supportsCappedQuality({capped_quality_formats:{hevc:["nv12","p010le"]}},"hevc","10")',context),true);
console.log('Optimization profile: controls adapt to copy, recompression and conversion — PASS');
{
  const boxes=['hevc','av1','vp9'].map(value=>({value,checked:true,disabled:false,parentElement:{title:''}}));
  const query=context.document.querySelectorAll,gpu=context.fixture.gpu,disabled=context.fixture.disabled_gpus;
  context.document.querySelectorAll=selector=>selector==='[data-rule="input_codecs"]'?boxes:[];
  const A={...nvEngine,id:'nvenc',gpu_id:'pci:0a',pci_bus:'0a',codecs:['h264','hevc']},B={...A,gpu_id:'pci:0b',pci_bus:'0b',codecs:['h264','hevc','av1']};
  const marks=(backends,{chosen=[],reserved=[],ready=true}={})=>{
    context.fixture.gpu={...gpu,ready,backends};context.fixture.disabled_gpus=reserved;chooseGpus(...chosen);
    vm.runInContext('state=fixture;syncInputCodecs()',context);
    assert.ok(boxes.every(b=>b.checked && Boolean(b.parentElement.title)===b.disabled),'the saved choice is kept');
    return boxes.filter(b=>b.disabled).map(b=>b.value).join();
  };
  get('backend').value='auto';
  get('operation').value='convert';assert.equal(marks([A]),'');assert.equal(get('recompress-codecs-help').hidden,true);
  get('operation').value='recompress';assert.equal(marks([A]),'av1,vp9');assert.equal(get('recompress-codecs-help').hidden,false);
  assert.equal(marks([A,B]),'vp9');
  assert.equal(marks([A,B],{chosen:['pci:0a']}),'av1,vp9');
  // A reserved or missing card, or an unfinished check, is a wait.
  assert.equal(marks([A,B],{reserved:['pci:0b']}),'vp9');
  assert.equal(marks([A],{chosen:['pci:0a','pci:0b']}),'vp9');
  assert.equal(marks([],{ready:false}),'vp9');
  gpu.checking=true;assert.equal(marks([A]),'vp9');delete gpu.checking;
  const signature=(operation,changes)=>{context.policyFixture={operation,gpus:['pci:0a'],...changes};return vm.runInContext('JSON.stringify(inventoryPolicy(policyFixture))',context);};
  assert.notEqual(signature('recompress',{}),signature('recompress',{gpus:['pci:0b']}));
  assert.equal(signature('convert',{}),signature('convert',{gpus:['pci:0b']}));
  const before=signature('recompress',{});context.fixture.gpu={...context.fixture.gpu,checked_at:12345};assert.notEqual(before,signature('recompress',{}));
  context.fixture.gpu=gpu;context.fixture.disabled_gpus=disabled;context.document.querySelectorAll=query;chooseGpus();
}
console.log('Recompression: input codecs without an encoder cannot be chosen — PASS');
context.measuredJob={id:'measured',kind:'sample',info:{video_bitrates:{original:8100000,result:6070000,scope:'scene'}}};
assert.match(vm.runInContext('comparisonBitrate(measuredJob,"original")',context),/8,10 Mbps/);
assert.match(vm.runInContext('comparisonBitrate(measuredJob,"result")',context),/6,07 Mbps/);
context.libraryFixture.items[0].info.video_bitrates={original:8100000,result:6070000,scope:'full'};
vm.runInContext('libraryData=libraryFixture;openLibrary("a".repeat(32))',context);
assert.match(get('library-detail').innerHTML,/<td id="library-bitrate-original-[^"]+">8,10 Mbps<\/td><td id="library-bitrate-result-[^"]+">6,07 Mbps<\/td>/);
console.log('Bitrate UI: original and resulting video bitrate in sample and detail — PASS');

// Size and bitrate are independent input conditions; VBR-only quality needs a limit.
vm.runInContext('initInputRules({input_size_mode:"above",input_size_gb:30,input_bitrate_mode:"at_most",input_bitrate_mbps:15})',context);
assert.equal(get('input_size_gb_field').hidden,false);
assert.equal(get('input_bitrate_mbps_field').hidden,false);
assert.equal(vm.runInContext('inputRuleValues().input_size_gb',context),30);
assert.equal(vm.runInContext('inputRuleValues().input_bitrate_mode',context),'at_most');
assert.match(vm.runInContext('ruleSummary({codec:"hevc",input_size_mode:"above",input_size_gb:30,input_bitrate_mode:"at_most",input_bitrate_mbps:15}).conditions',context),/> 30 GB · ≤ 15 Mbps/);
get('input_size_mode').value='any';vm.runInContext('syncInputThresholds()',context);assert.equal(get('input_size_gb_field').hidden,true);
assert.match(vm.runInContext('inputBitrateText({video_bitrate:12500000})',context),/12,50 Mbps vídeo/);
assert.doesNotMatch(vm.runInContext('inputBitrateText({stable:true,path:"film.mkv",video_bitrate:12500000,video_bitrate_source:"metadata"})',context),/<button|data-measure-bitrate/);
assert.equal(vm.runInContext('inputBitrateText({stable:true,path:"film.mkv"})',context),'Bitrate no disponible');
get('operation').value='convert';get('limit_mode').value='bitrate_target';get('quality_mode').value='disabled';
get('quality_mode').options=[{value:'balanced'},{value:'disabled'}];vm.runInContext('syncQuality()',context);
assert.equal(get('quality_mode').options[1].disabled,false);
assert.equal(get('quality').disabled,true);
get('limit_mode').value='none';vm.runInContext('syncQuality()',context);
assert.equal(get('quality_mode').value,'balanced');assert.equal(get('quality_mode').options[1].disabled,false);
get('quality_mode').value='disabled';get('perceptual').checked=false;
get('limit_mode').options=[{value:'none'},{value:'bitrate_percent',disabled:false},{value:'bitrate_target',disabled:false}];
vm.runInContext('activateDisabledQuality($("quality_mode"),$("perceptual"),$("limit_mode"));syncQuality()',context);
assert.equal(get('quality_mode').value,'disabled');assert.equal(get('limit_mode').value,'none');
assert.equal(get('perceptual').checked,true);assert.equal(get('bitrate_reduction').disabled,true);
get('limit_mode').value='none';vm.runInContext('syncQuality()',context);
const previewQuality = get('preview-target-quality_mode'), previewPerceptual = get('preview-target-perceptual'), previewLimit = get('preview-target-limit_mode');
previewQuality.value='disabled';previewPerceptual.checked=false;previewLimit.value='none';
previewLimit.options=[{value:'none'},{value:'bitrate_percent',disabled:false}];
assert.equal(previewLimit.value,'none');
console.log('Input conditions and bitrate-only quality controls — PASS');

// Preview operation is independent of the selected conversion rule.
const previousPreviewGPU=context.fixture.gpu;
context.fixture.gpu={ready:true,backends:[{...verifiedNewNV,hdr_repack_verified:true,hdr_enabled:true,scale_modes:["fast","quality"],
  bitrate_formats:{hevc:["nv12","p010le"],h264:["nv12"]},capped_quality_formats:{hevc:["p010le"]}}]};
context.previewInput={width:3840,height:2160,codec:"hevc",bit_depth:10,hdr:"Dolby Vision",
  hdr10plus:true,dv_profile:8,dv_compatibility_id:1,dv_el_present:false};
context.previewDefaults={...context.fixture.settings,operation:"convert",gpu:"auto",codec:"h264",
  container:"mp4",bit_depth:"8",resolution:"1080",scale_mode:"quality",quality_mode:"balanced",
  perceptual:true,perceptual_trial:true,viewing_display:"uhd_living",color:"sdr",tone_mapping:"mobius",
  sharpen:"medium",brightness:.05,contrast:1.1,gamma:.95,saturation:1.1,denoise:true,deinterlace:true,
  limit_mode:"bitrate_percent",bitrate_reduction:30,target_mbps:25,target_gb:30,quality:23};
const fields=vm.runInContext('previewFields',context);
assert.equal(fields.operation.length,2);
assert.equal(fields.viewing_display.includes('none'),false);
assert.equal(fields.tone_mapping.includes('none'),false);
for (const [key,choices] of Object.entries(fields)) {
  const select=html.match(new RegExp(`<select id="${key}"[^>]*>([\\s\\S]*?)<\\/select>`));
  assert.ok(select,`Missing profile select ${key}`);
  const options=Array.from(select[1].matchAll(/<option value="([^"]+)"[^>]*>([\s\S]*?)<\/option>/g),([,value,label])=>({value,text:label.trim().replace(/\s+/g,' ')}));
  const label=html.match(new RegExp(`<label for="${key}"[^>]*>([\\s\\S]*?)<\\/label\\s*>`));
  assert.ok(label,`Missing profile label ${key}`);
  get(key).options=options;
  get(key).labels=[{textContent:label[1]}];
  const control=get('preview-target-'+key);
  control.options=choices.map(value=>({value}));
  control.value=context.previewDefaults[key];
  for (const value of choices) assert.ok(options.some(option=>option.value===value)||(['codec','container'].includes(key)&&value==='original'));
}
get('preview-target-gpu').value='auto';
get('preview-target-perceptual').checked=true;
get('preview-target-screen_resolution').value='2160';
get('preview-target-screen_inches').value='65';
get('preview-target-viewing_distance').value='3';
for (const key of ["quality","brightness","contrast","gamma","saturation","bitrate_reduction","target_mbps","target_gb"])
  get('preview-target-'+key).value=String(context.previewDefaults[key]);
vm.runInContext('state=fixture;previewInfo=previewInput;previewBase=previewDefaults;previewVariants([previewDefaults])',context);
const comparisonFieldsMarkup=get('preview-variants').innerHTML;
for (const [key,choices] of Object.entries(fields)) {
  const selectMarkup=comparisonFieldsMarkup.match(new RegExp(`<select id="preview-target-${key}"[^>]*>([\\s\\S]*?)<\\/select>`))[1];
  for (const value of choices) {
    const expected=get(key).options.find(option=>option.value===value)?.text||'Mantener original';
    const option=selectMarkup.match(new RegExp(`<option value="${value}"[^>]*>([\\s\\S]*?)<\\/option>`));
    assert.equal(option[1],expected,`${key}: ${value}`);
  }
  assert.ok(comparisonFieldsMarkup.includes(`for="preview-target-${key}">${get(key).labels[0].textContent.trim().replace(/\s+/g,' ')}</label>`),key);
}
assert.match(comparisonFieldsMarkup,/Automático · Priorizar calidad/);
assert.match(comparisonFieldsMarkup,/Automático · Priorizar compresión/);
get('preview-target-operation').value='';
vm.runInContext('previewVariants([{...previewDefaults,operation:""}])',context);
assert.match(get('preview-variants').innerHTML,/<select id="preview-target-operation" required><option value="" disabled selected>Selecciona una opción<\/option>/);
assert.equal(get('preview-create').disabled,true);
assert.equal(get('preview-target-note').textContent,'Selecciona la operación.');
assert.equal(get('preview-target-resolution').hidden,true);
get('preview-target-operation').value='convert';
vm.runInContext('syncPreviewVariants()',context);
assert.match(get('preview-variants').innerHTML,/id="preview-target-operation"/);
assert.match(get('preview-variants').innerHTML,/Recomprimir vídeo/);
assert.equal(get('preview-target-codec').hidden,false);
assert.equal(get('preview-target-resolution').hidden,false);
get('preview-target-operation').value='recompress';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-target-codec').hidden,true);
assert.equal(get('preview-target-resolution-label').hidden,true);
assert.equal(get('preview-target-image-adjustments').hidden,true);
assert.equal(get('preview-target-container').value,'mp4');
assert.equal(get('preview-create').disabled,true);
get('preview-target-container').value='original';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-create').disabled,false);
assert.equal(get('preview-target-quality_mode').hidden,false);
const recompression=vm.runInContext('previewProfile("target")',context);
assert.equal(recompression.operation,'recompress');
for(const [key,value] of Object.entries({codec:"hevc",color:"preserve",resolution:"original",bit_depth:"auto",
  scale_mode:"auto",denoise:false,deinterlace:false,sharpen:"off",brightness:0,contrast:1,gamma:1,saturation:1}))
  assert.equal(recompression[key],value);
assert.equal(recompression.perceptual_trial,true);
assert.equal(recompression.limit_mode,'bitrate_percent');
get('preview-target-operation').value='convert';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-target-codec').hidden,false);
assert.equal(get('preview-target-resolution').hidden,false);
assert.equal(get('preview-target-image-adjustments').hidden,false);
const conversion=vm.runInContext('previewProfile("target")',context);
assert.equal(conversion.operation,'convert');
assert.equal(conversion.codec,'h264');
assert.equal(conversion.resolution,'1080');
assert.equal(conversion.color,'sdr');
assert.equal(conversion.sharpen,'medium');
assert.equal(conversion.brightness,.05);
context.previewInput.dv_profile=7;
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-target-operation').options.find(o=>o.value==='recompress').disabled,true);
context.previewInput.dv_profile=8;
// No selection is automatically changed and the submit button reflects the validity of the form.
Object.assign(context.previewDefaults,{operation:"recompress",codec:"original",container:"original",
  bit_depth:"auto",resolution:"original",scale_mode:"auto",color:"preserve",tone_mapping:"bt.2390",
  quality_mode:"disabled",limit_mode:"none",viewing_display:"uhd_living",perceptual:false,perceptual_trial:false});
for (const key of Object.keys(fields)) get('preview-target-'+key).value=context.previewDefaults[key];
get('preview-target-perceptual').checked=false;
vm.runInContext('previewBase=previewDefaults;previewVariants([previewDefaults])',context);
assert.equal(get('preview-create').disabled,true);
assert.equal(get('preview-target-operation').value,'recompress');
assert.equal(previewQuality.value,'disabled');
assert.equal(previewLimit.value,'none');
get('preview-target-limit_mode').value='bitrate_percent';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(previewQuality.value,'disabled');
assert.equal(get('preview-create').disabled,false);
previewLimit.value='none';previewPerceptual.checked=true;
get('preview-form').oninput({target:{id:'preview-target-perceptual'}});
assert.equal(get('preview-target-viewing_display').value,'uhd_living');
assert.equal(get('preview-create').disabled,false);
get('preview-target-viewing_display').value='uhd_close';
get('preview-form').oninput({target:{id:'preview-target-viewing_display'}});
assert.equal(get('preview-target-viewing_display').value,'uhd_close');
previewPerceptual.checked=false;
get('preview-form').oninput({target:{id:'preview-target-perceptual'}});
previewPerceptual.checked=true;
get('preview-form').oninput({target:{id:'preview-target-perceptual'}});
assert.equal(get('preview-target-viewing_display').value,'uhd_close');
assert.equal(get('preview-create').disabled,false);
assert.equal(previewQuality.value,'disabled');
assert.equal(previewLimit.value,'none');
for (const [width,height,display] of [[1920,1080,'uhd_close'],[1280,720,'uhd_living'],[1280,720,'fhd'],[1920,1080,'fhd']]) {
  context.previewInput.width=width;context.previewInput.height=height;
  get('preview-target-viewing_display').value=display;
  vm.runInContext('syncPreviewVariants()',context);
  assert.equal(get('preview-create').disabled,false);
  const profile=vm.runInContext('previewProfile("target")',context);
  assert.equal(profile.quality_mode,'disabled');
  assert.equal(profile.limit_mode,'none');
  assert.equal(profile.perceptual_trial,true);
  assert.equal(profile.viewing_display,display);
  assert.equal(profile.resolution,'original');
}
context.previewInput.width=3840;context.previewInput.height=2160;
previewLimit.value='size_target';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(previewPerceptual.checked,true);
assert.equal(get('preview-create').disabled,true);
previewPerceptual.checked=false;
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-create').disabled,false);
previewLimit.value='none';previewQuality.value='quality';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-create').disabled,false);
assert.equal(previewLimit.value,'none');
get('preview-target-operation').value='convert';
get('preview-target-resolution').value='1080';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-target-color').value,'preserve');
assert.equal(get('preview-create').disabled,true);
get('preview-target-color').value='sdr';
vm.runInContext('syncPreviewVariants()',context);
assert.equal(get('preview-target-tone_mapping').value,'bt.2390');
assert.equal(get('preview-create').disabled,false);
assert.equal(previewLimit.value,'none');
assert.equal(previewQuality.value,'quality');
assert.equal(get('preview-target-operation').value,'convert');
context.fixture.gpu=previousPreviewGPU;
console.log('Preview neutral defaults and independent controls — PASS');
console.log('Preview operation: independent choice, source preservation, validated HDR and reversible conversion controls — PASS');


// The default profile is relevant only when unmatched files use it. Explicit
// rule editing stays available even if all unmatched files are skipped.
context.fixture.routing={fallback:'default',rules:[{id:'motion-rule',name:'Regla HEVC',enabled:true,settings:{...context.fixture.settings,codec:'hevc'}}]};
context.window={confirm:()=>true};
get('rule-editor-title').scrollIntoView=()=>{};
get('rule-name').focus=()=>{};
vm.runInContext('state=fixture;editingRule=null;profileDirty=false;renderRouting()',context);
assert.equal(get('profile-form').hidden,false);
assert.equal(get('edit-default-profile').hidden,false);
context.fixture.routing.fallback='skip';
vm.runInContext('renderRouting()',context);
assert.equal(get('profile-form').hidden,true);
assert.equal(get('edit-default-profile').hidden,true);
assert.match(get('conversion-rules-list').innerHTML,/Regla HEVC/);
vm.runInContext('selectProfile(fixture.routing.rules[0],false,true)',context);
assert.equal(get('profile-form').hidden,false);
assert.equal(get('rule-editor-fields').hidden,false);
assert.equal(get('save-profile-label').textContent,'Guardar regla');
vm.runInContext('renderRouting()',context);
assert.equal(get('profile-form').hidden,false);
vm.runInContext('selectProfile(null,false,true)',context);
assert.equal(get('profile-form').hidden,true);
get('new-rule').onclick();
assert.equal(get('profile-form').hidden,false);
assert.equal(get('rule-editor-title').textContent,'Nueva regla');
vm.runInContext('selectProfile(null,false,true)',context);
assert.equal(get('profile-form').hidden,true);
context.fixture.routing.fallback='default';
vm.runInContext('renderRouting()',context);
assert.equal(get('profile-form').hidden,false);
assert.equal(get('edit-default-profile').hidden,false);
(async()=>{
  context.fetch=async (url,options)=>({status:200,ok:true,json:async()=>JSON.parse(options.body)});
  vm.runInContext('profileDirty=true',context);
  context.window.confirm=()=>false;
  get('rule-fallback').value='skip';
  await get('rule-fallback').onchange();
  assert.equal(get('rule-fallback').value,'default');
  assert.equal(get('profile-form').hidden,false);
  context.window.confirm=()=>true;
  get('rule-fallback').value='skip';
  await get('rule-fallback').onchange();
  assert.equal(get('profile-form').hidden,true);
  assert.equal(vm.runInContext('profileDirty',context),false);
  get('rule-fallback').value='default';
  await get('rule-fallback').onchange();
  assert.equal(get('profile-form').hidden,false);
  assert.equal(get('edit-default-profile').hidden,false);
  console.log('Rules UI: skip hides only the default profile, rule editing and re-enabling work — PASS');

  // The inventory reports the server's actual analysis progress and shows
  // the first file before the remaining files arrive.
  for (const id of ['refresh-files','files-list','files-progress']) {
    get(id).setAttribute=function(name,value){this[name]=value;};
    get(id).removeAttribute=function(name){delete this[name];};
  }
  context.TextDecoder=TextDecoder;
  const event=(processed,total,file)=>Buffer.from(JSON.stringify({processed,total,file})+'\n');
  const completedJob={id:'doneA',state:'completed',created:1,output_size:512};
  const fileA={path:'A.mkv',size:1024,stable:true,video_bitrate:8000000,source_fingerprint:'sourceA',job:completedJob,result:completedJob,completed_count:1,details:{codec:'hevc',width:3840,height:2160,bit_depth:10,hdr:'Dolby Vision',duration:3600,fps:23.976,audio:[{language:'spa',codec:'eac3',channels:6,default:true}],subtitle:[{language:'spa',codec:'subrip',forced:true}]}};

  const fileB={path:'B.mkv',size:2048,stable:true,video_bitrate:12000000};
  let readCount=0, finishRead;
  const reader={read(){
    readCount++;
    if(readCount===1)return Promise.resolve({value:event(0,2,null),done:false});
    if(readCount===2)return Promise.resolve({value:event(1,2,fileA),done:false});
    if(readCount===3)return new Promise(resolve=>{finishRead=resolve;});
    return Promise.resolve({done:true});
  },releaseLock(){}};
  context.fetch=async()=>({ok:true,status:200,body:{getReader:()=>reader}});
  vm.runInContext('files=[];filesLoading=false;filesLoadAttempted=false',context);
  const loading=vm.runInContext('loadFiles()',context);
  assert.equal(get('refresh-files').disabled,true);
  assert.equal(get('refresh-files-label').textContent,'Actualizando…');
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(get('files-progress').value,1);
  assert.equal(get('files-scan-count').textContent,'1 / 2');
  assert.match(get('files-list').innerHTML,/A.mkv/);
  assert.doesNotMatch(get('files-list').innerHTML,/B.mkv/);
  finishRead({value:event(2,2,fileB),done:false});
  await loading;
  assert.equal(get('refresh-files').disabled,false);
  assert.equal(get('refresh-files-label').textContent,'Actualizar');
  assert.equal(get('files-progress').hidden,true);
  assert.match(get('files-status').textContent,/2 archivos · 1 procesado · 2 disponibles/);
  assert.match(get('files-list').innerHTML,/B.mkv/);
  assert.match(get('files-list').innerHTML,/file-processed[^>]*>.*#check.*Procesado/);
  assert.match(get('files-list').innerHTML,/data-enqueue="A.mkv"[^>]*>Procesar<\/button>/);
  assert.doesNotMatch(get('files-list').innerHTML,/Ver resultado|Probar ajustes|Procesar de nuevo|Reintentar|Añadir a cola/);
  get('file-detail-dialog').showModal=function(){this.open=true;};
  get('file-detail-dialog').close=function(){this.open=false;};
  vm.runInContext('openFileDetail("A.mkv")',context);
  assert.equal(get('file-detail-dialog').open,true);
  assert.equal(get('file-detail-title').focusOptions.preventScroll,true);
  assert.equal(get('file-detail-path').textContent,'A.mkv');
  assert.match(get('file-detail-facts').innerHTML,/3840 × 2160/);
  assert.match(get('file-detail-facts').innerHTML,/Español · EAC3 · 6 canales · predeterminado/);
  assert.match(get('file-detail-facts').innerHTML,/Última salida/);
  assert.equal(get('file-detail-result').hidden,false);
  assert.equal(get('file-detail-preview').disabled,false);
  get('close-file-detail').onclick();
  get('file-filter').value='processed';vm.runInContext('renderFiles()',context);
  assert.match(get('files-list').innerHTML,/A.mkv/);
  assert.doesNotMatch(get('files-list').innerHTML,/B.mkv/);
  get('file-filter').value='all';
  context.fixture.jobs=[{id:'newA',state:'running',created:2,progress:15,source_fingerprint:'sourceA',kind:'full'}];
  vm.runInContext('state=fixture;syncFileJobs();renderFiles()',context);
  assert.match(get('files-list').innerHTML,/Procesando · 15%/);
  assert.match(get('files-list').innerHTML,/data-enqueue="A.mkv" disabled[^>]*>Procesar/);
  context.fixture.jobs[0]={...context.fixture.jobs[0],state:'completed',output_size:300,progress:100};
  vm.runInContext('syncFileJobs();renderFiles()',context);
  vm.runInContext('openFileDetail("A.mkv")',context);
  assert.match(get('file-detail-facts').innerHTML,/2 resultados/);
  assert.equal(vm.runInContext('files.find(f=>f.path==="A.mkv").result.id',context),'newA');
  get('close-file-detail').onclick();
  // Navigation reuses the loaded inventory; manual refresh and rule changes
  // request a new list while preserving the previous rows.
  let finishResponse, inventoryCalls=0;
  context.fetch=()=>new Promise(resolve=>{inventoryCalls++;finishResponse=resolve;});
  vm.runInContext('show("activity");show("files")',context);
  assert.equal(inventoryCalls,0);
  assert.equal(get('refresh-files').disabled,false);
  assert.match(get('files-list').innerHTML,/A.mkv/);
  // A page reload restores the completed inventory using browser-session storage.
  vm.runInContext('files=[];filesLoadAttempted=false;filesCacheChecked=false;filesInventorySignature=null;show("activity");show("files")',context);
  assert.equal(inventoryCalls,0);
  assert.match(get('files-list').innerHTML,/A.mkv/);
  // Changing quality on a rule that does not skip compliant files cannot change input eligibility.
  vm.runInContext('fixture.routing.rules[0].settings.quality=31;show("activity");show("files")',context);
  assert.equal(inventoryCalls,0);
  const updatedFiles=get('refresh-files').onclick();
  assert.equal(inventoryCalls,1);
  assert.equal(get('refresh-files').disabled,true);
  assert.match(get('files-list').innerHTML,/A.mkv/);
  finishResponse({ok:true,status:200,text:async()=>event(0,0,null).toString()});
  await updatedFiles;
  assert.equal(get('refresh-files').disabled,false);
  assert.match(get('files-status').textContent,/0 archivos/);
  context.fixture.routing.fallback=context.fixture.routing.fallback==='skip'?'default':'skip';
  vm.runInContext('show("activity");show("files")',context);
  assert.equal(inventoryCalls,2);
  assert.equal(get('refresh-files').disabled,true);
  finishResponse({ok:true,status:200,text:async()=>event(0,0,null).toString()});
  await new Promise(resolve=>setImmediate(resolve));
  vm.runInContext('show("activity");show("files")',context);
  assert.equal(inventoryCalls,2);
  // A stalled stream must release the update button and preserve the last complete list.
  context.fixtureFile=fileA;
  vm.runInContext('files=[fixtureFile];filesUpdatedAt="19:20"',context);
  let timeout;
  context.setTimeout=(fn,ms)=>{ if(ms===45000) timeout=fn; };
  context.fetch=async (url,{signal})=>({
    ok:true,status:200,body:{getReader:()=>({
      read:()=>new Promise((resolve,reject)=>signal.addEventListener("abort",()=>reject(signal.reason))),
      releaseLock(){}
    })}
  });
  const stalled=get('refresh-files').onclick();
  await new Promise(resolve=>setImmediate(resolve));
  timeout();
  await stalled;
  assert.equal(get('refresh-files').disabled,false);
  assert.equal(get('files-progress').hidden,true);
  assert.match(get('files-status').textContent,/45 segundos/);
  assert.match(get('files-list').innerHTML,/A.mkv/);
  context.fetch=async()=>({ok:true,status:200,text:async()=>event(1,1,fileB).toString()});
  await get('refresh-files').onclick();
  assert.match(get('files-list').innerHTML,/B.mkv/);
  context.setTimeout=()=>{};
  console.log('Files cache: navigation, reload and quality edits reuse inventory; explicit refresh and changed selection rules reload — PASS');
  assert.match(html,/class="button primary" id="refresh-files"/);
  console.log('Files UI: automatic load, actual progress, incremental rows, refresh keeps the list — PASS');

  // The source dialog remains visible while preview data is loading; the
  // prepared destination opens before the source closes and starts at its top.
  context.modalFile=fileA;
  context.fixture.gpu={ready:true,backends:[nvEngine]};
  vm.runInContext('state=fixture;files=[modalFile];previewVariants=()=>{};syncPreviewTime=()=>{};openFileDetail("A.mkv")',context);
  const transition=[];
  get('preview-dialog').open=false;
  get('preview-dialog').scrollTop=150;
  get('file-detail-dialog').scrollTop=47;
  get('preview-dialog').showModal=function(){this.open=true;transition.push('preview-open');};
  get('preview-title').focus=function(options){this.focusOptions=options;transition.push('preview-focus');};
  get('file-detail-dialog').close=function(){this.open=false;transition.push('file-close');};
  get('preview-duration').options=[{value:'3'},{value:'5'},{value:'10'},{value:'15'}];
  const info={duration:600,width:3840,height:2160,codec:'hevc',hdr:'SDR',profile:{...context.fixture.settings,operation:'convert',backend:'auto',gpu:'auto',codec:'hevc',quality_mode:'balanced',limit_mode:'none'}};
  let resolvePreview;
  context.fetch=()=>new Promise(resolve=>{resolvePreview=resolve;});
  const opening=vm.runInContext('openPreview("A.mkv",$("file-detail-dialog"))',context);
  assert.equal(get('file-detail-dialog').open,true);
  assert.equal(get('preview-dialog').open,false);
  resolvePreview({ok:true,status:200,json:async()=>info});
  await opening;
  // The saved profile is ready to compare; starting from scratch is a choice.
  assert.equal(vm.runInContext('previewBase.operation',context),'convert');
  assert.equal(vm.runInContext('previewBase.codec',context),'hevc');
  assert.equal(vm.runInContext('previewBase.quality_mode',context),'balanced');
  assert.equal(get('preview-origin').textContent,'Ajustes del perfil predeterminado');
  assert.equal(Number(get('preview-start').value),150);
  assert.equal(vm.runInContext('previewRecompressionAllowed({...previewInfo,codec:"vp9"})',context),false);
  get('preview-reset').onclick();
  assert.equal(vm.runInContext('previewBase.operation',context),'');
  assert.equal(vm.runInContext('previewBase.viewing_display',context),'uhd_living');
  assert.equal(vm.runInContext('previewBase.tone_mapping',context),'bt.2390');
  assert.equal(vm.runInContext('previewBase.resolution',context),'original');
  assert.equal(vm.runInContext('previewBase.quality_mode',context),'disabled');
  assert.equal(vm.runInContext('previewBase.limit_mode',context),'none');
  assert.equal(vm.runInContext('previewBase.perceptual',context),false);
  assert.equal(get('preview-create').disabled,true);
  get('preview-reset').onclick();
  assert.equal(vm.runInContext('previewBase.operation',context),'convert');
  assert.equal(get('preview-dialog').open,true);
  assert.equal(get('file-detail-dialog').open,false);
  assert.equal(get('preview-title').focusOptions.preventScroll,true);
  assert.equal(get('preview-dialog').scrollTop,0);
  assert.deepEqual(transition,['preview-open','preview-focus','file-close','preview-focus']);
  assert.equal(get('preview-back').hidden,false);
  get('preview-dialog').close=function(){this.open=false;};
  get('preview-back').onclick();
  assert.equal(get('preview-dialog').open,false);
  assert.equal(get('file-detail-dialog').open,true);
  assert.equal(get('file-detail-path').textContent,'A.mkv');
  assert.equal(get('file-detail-dialog').scrollTop,47);
  assert.equal(get('file-detail-title').focusOptions.preventScroll,true);
  const cancelledOpening=vm.runInContext('openPreview("A.mkv",$("file-detail-dialog"))',context);
  get('file-detail-dialog').close();
  resolvePreview({ok:true,status:200,json:async()=>info});
  await cancelledOpening;
  assert.equal(get('preview-dialog').open,false);
  get('library-dialog').close=function(){this.open=false;};
  vm.runInContext('libraryData=libraryFixture;openLibrary("c".repeat(32))',context);
  get('library-dialog').scrollTop=72;
  const fromLibrary=vm.runInContext('openPreview("Film.mkv",$("library-dialog"))',context);
  resolvePreview({ok:true,status:200,json:async()=>info});
  await fromLibrary;
  assert.equal(get('library-dialog').open,false);
  get('preview-back').onclick();
  assert.equal(get('preview-dialog').open,false);
  assert.equal(get('library-dialog').open,true);
  assert.equal(get('library-dialog').scrollTop,72);
  assert.equal(vm.runInContext('libraryJob.id',context),'c'.repeat(32));
  console.log('Dialogs: stable transitions, return to file and library version, cancelled opening — PASS');


})().catch(error=>{console.error(error);process.exitCode=1;});
// Viewing conditions are per profile, and explicit trials are file actions.
assert.match(html.slice(html.indexOf('id="view-profile"'), html.indexOf('id="view-settings"')), /id="viewing_display"/);
assert.doesNotMatch(html.slice(html.indexOf('id="view-settings"')), /id="viewing_display"/);
assert.doesNotMatch(html, /id="file-detail-perceptual"/);
assert.match(html, /id="file-detail-preview"[^>]*>Probar ajustes<\/button>/);
assert.match(fs.readFileSync("hwencoderx/static/app.js","utf8"), /Análisis perceptual de la muestra/);
assert.doesNotMatch(html, /Configurar perfiles A y B/);
get('viewing_display').value='custom';vm.runInContext('syncViewingSettings()',context);
assert.equal(get('perceptual-custom-fields').hidden,false);
context.perceptualProgress={state:'running',analysis:{phase:'perceptual',percent:25},source:'Video.mkv'};
assert.match(vm.runInContext('jobProgress(perceptualProgress)',context),/Análisis perceptual/);
assert.ok(html.indexOf('id="perceptual-controls"')<html.indexOf('id="quality_mode"'));
assert.ok(html.indexOf('id="perceptual-controls"')<html.indexOf('id="limit_mode"'));
vm.runInContext('profileQualityBeforePerceptual=null',context);
get('operation').value='convert';
get('quality_mode').value='manual';
get('limit_mode').value='size_target';
get('perceptual').checked=false;
vm.runInContext('syncQuality()',context);
assert.equal(get('perceptual').disabled,false);
assert.equal(get('quality_mode').disabled,false);assert.equal(get('limit_mode').disabled,false);
get('perceptual').checked=true;
vm.runInContext('syncQuality();syncCapabilities()',context);
assert.equal(get('quality_mode').value,'disabled');assert.equal(get('limit_mode').value,'none');
assert.equal(get('quality_mode').disabled,true);assert.equal(get('limit_mode').disabled,true);
assert.equal(get('manual-quality').hidden,true);assert.equal(get('size-target-field').hidden,true);
assert.equal(get('quality').disabled,true);assert.equal(get('target_gb').disabled,true);
assert.equal(get('perceptual-display-fields').hidden,false);
assert.match(get('limit-mode-help').textContent,/perceptual determina/);
const purePerceptualProfile=vm.runInContext('conversionSettings()',context);assert.equal(purePerceptualProfile.perceptual,true);assert.equal(purePerceptualProfile.quality_mode,'disabled');assert.equal(purePerceptualProfile.limit_mode,'none');
get('perceptual').checked=false;vm.runInContext('syncQuality()',context);
assert.equal(get('quality_mode').value,'manual');assert.equal(get('limit_mode').value,'size_target');
assert.equal(get('quality_mode').disabled,false);assert.equal(get('limit_mode').disabled,false);
assert.equal(get('manual-quality').hidden,false);assert.equal(get('size-target-field').hidden,false);
get('operation').value='recompress';get('quality_mode').value='quality';get('limit_mode').value='bitrate_percent';
get('perceptual').checked=true;vm.runInContext('syncQuality()',context);
assert.equal(get('quality_mode').value,'disabled');assert.equal(get('limit_mode').value,'none');
assert.equal(get('quality_mode').disabled,true);assert.equal(get('limit_mode').disabled,true);
get('perceptual').checked=false;vm.runInContext('syncQuality()',context);
assert.equal(get('quality_mode').value,'quality');assert.equal(get('limit_mode').value,'bitrate_percent');
get('operation').value='copy';get('perceptual').checked=true;vm.runInContext('syncQuality()',context);
assert.equal(get('perceptual').disabled,true);assert.equal(get('perceptual').checked,false);
assert.equal(get('quality_mode').disabled,true);assert.equal(get('limit_mode').disabled,true);
get('operation').value='convert';context.fixture.perceptual_available=false;get('perceptual').checked=true;
vm.runInContext('syncQuality()',context);assert.equal(get('perceptual').disabled,true);assert.equal(get('quality_mode').disabled,false);
delete context.fixture.perceptual_available;
get('quality_mode').value='balanced';get('limit_mode').value='none';vm.runInContext('syncQuality()',context);
console.log('Perceptual profile UI: prioritizes analysis, locks quality and limits, restores previous choices — PASS');

// Explain the quality target and actual perceptual loss on a failed or successful sample.
context.perceptualResult={perceptual:{selected:{passed:false,score:104.16,reference:109.14,worst_drop:4.98,worst_p95_drop:8.5,resolution:"original"},target_drop:3,target_p95_drop:7,range:"SDR",scene_count:2,seconds:20.2}};
let qualityText=vm.runInContext('perceptualText(perceptualResult)',context);
assert.match(qualityText,/Pérdida perceptual superior al objetivo de calidad/);
assert.match(qualityText,/4,98 puntos de pérdida \(máx\. 3\)/);
assert.match(qualityText,/8,5 puntos de pérdida \(máx\. 7\)/);
assert.match(qualityText,/109,14 → 104,16/);
context.perceptualResult.perceptual.selected.passed=true;
context.perceptualResult.perceptual.selected.worst_drop=2.2;
context.perceptualResult.perceptual.selected.worst_p95_drop=5.1;
assert.match(vm.runInContext('perceptualText(perceptualResult)',context),/Calidad dentro del objetivo/);
console.log('Perceptual quality: measured loss and thresholds are displayed — PASS');

// A completed preview can be larger than its reference and miss the quality target.
context.comparisonFixture={id:"test",jobs:[{id:"y".repeat(32),state:"completed",progress:100,settings:{quality_mode:"quality",gpu:"auto",color:"sdr",codec:"hevc",operation:"convert",perceptual:true},gpu_name:"Quadro P1000",input_size:1000000000,output_size:19603645,info:{preview_original:{codec:"h264",hdr:"SDR",width:1920,height:1080,bit_depth:8,fps:23.976,duration:16,size:15182630},output:{codec:"hevc",hdr:"SDR",width:1920,height:1080,bit_depth:8,fps:23.976,duration:16},video_bitrates:{original:7602059,result:9816433,scope:"scene"}},resolved:{label:"Perceptual · Priorizar calidad",value:11,perceptual:{selected:{passed:false,score:102.35,reference:107.78,worst_drop:5.84,worst_p95_drop:7.22,resolution:"original"},target_drop:3,target_p95_drop:7,scene_count:2,seconds:18.4}}}]};
vm.runInContext('renderComparison(comparisonFixture,true)',context);
let comparisonMarkup=get('preview-cards').innerHTML;
assert.doesNotMatch(comparisonMarkup,/Enfoque ·/);
for (const [sharpen,label] of [["light","Suave"],["medium","Medio"]]) {
  Object.assign(context.comparisonFixture.jobs[0].settings,{operation:"convert",sharpen});
  vm.runInContext('renderComparison(comparisonFixture,true)',context);
  assert.match(get('preview-cards').innerHTML,new RegExp('Enfoque · '+label));
}
context.comparisonFixture.jobs[0].settings.operation="recompress";
vm.runInContext('renderComparison(comparisonFixture,true)',context);
assert.doesNotMatch(get('preview-cards').innerHTML,/Enfoque ·/);
Object.assign(context.comparisonFixture.jobs[0].settings,{operation:"convert",sharpen:"off"});
vm.runInContext('renderComparison(comparisonFixture,true)',context);
comparisonMarkup=get('preview-cards').innerHTML;
assert.match(comparisonMarkup,/La muestra ocupa 29,1 % más/);
assert.match(comparisonMarkup,/9,82 Mbps · 29,1 % más/);
assert.match(comparisonMarkup,/Por debajo del objetivo de calidad/);
assert.match(comparisonMarkup,/5,84 puntos en la escena más exigente \(máximo 3\)/);
assert.match(comparisonMarkup,/7,22 puntos \(máximo 7\)/);
assert.match(comparisonMarkup,/Ver métricas VMAF/);
assert.match(comparisonMarkup,/class="button primary" data-preview-adjust>Cambiar ajustes/);
assert.match(comparisonMarkup,/class="button secondary" data-preview-apply/);
assert.match(comparisonMarkup,/comparison-actions-three/);
assert.match(comparisonMarkup,/title="Procesar con estos ajustes">Procesar<\/button>/);
assert.equal((comparisonMarkup.match(/<dt>Tamaño de muestra<\/dt>/g)||[]).length,2);
context.comparisonFixture.jobs[0].output_size=10000000;
context.comparisonFixture.jobs[0].info.video_bitrates.result=5000000;
context.comparisonFixture.jobs[0].resolved.perceptual.selected.passed=true;
context.comparisonFixture.jobs[0].resolved.perceptual.selected.worst_drop=2.1;
context.comparisonFixture.jobs[0].resolved.perceptual.selected.worst_p95_drop=6.9;
vm.runInContext('renderComparison(comparisonFixture,true)',context);
comparisonMarkup=get('preview-cards').innerHTML;
assert.match(comparisonMarkup,/La muestra ocupa 34,1 % menos/);
assert.match(comparisonMarkup,/Dentro del objetivo de calidad/);
assert.doesNotMatch(comparisonMarkup,/data-preview-adjust/);
assert.match(comparisonMarkup,/class="button primary" data-preview-apply/);
context.comparisonFixture.jobs[0].state='skipped';
context.comparisonFixture.jobs[0].detail='Ningún ajuste probado reduce el tamaño original.';
vm.runInContext('renderComparison(comparisonFixture,true)',context);
comparisonMarkup=get('preview-cards').innerHTML;
assert.match(comparisonMarkup,/Ningún ajuste probado reduce el tamaño original/);
assert.match(comparisonMarkup,/data-preview-adjust/);
assert.doesNotMatch(comparisonMarkup,/data-preview-apply/);
console.log('Sample comparison: matching technical fields, clear size increase, quality target and adjustment action — PASS');

context.fixedQuality={quality_measurement:{target_drop:7.5,target_p95_drop:11,display:{analysis_width:3840,analysis_height:2160},
    scene_count:2,seconds:12,selected:{passed:true,worst_drop:6.35,worst_p95_drop:7.21,score:103.5,reference:109.7}}};
assert.match(vm.runInContext('comparisonQuality(fixedQuality)',context),/Calidad medida/);
assert.match(vm.runInContext('comparisonQuality(fixedQuality)',context),/6,35 puntos/);
const previousOutputSize=context.comparisonFixture.jobs[0].output_size;
const originalSize=context.comparisonFixture.jobs[0].info.preview_original.size;
context.comparisonFixture.jobs[0].state="completed";
context.comparisonFixture.jobs[0].output_size=Math.round(originalSize*.999);
context.comparisonFixture.jobs[0].resolved=context.fixedQuality;
vm.runInContext('renderComparison(comparisonFixture,true)',context);
assert.match(get('preview-cards').innerHTML,/comparison-outcome "><strong>Tamaño prácticamente igual/);
// Legacy automatic results can carry VMAF data; hide it for ordinary presets.
Object.assign(context.comparisonFixture.jobs[0].settings,{quality_mode:"balanced",perceptual:false,perceptual_trial:false});
context.comparisonFixture.jobs[0].resolved={quality_measurement:{...context.fixedQuality.quality_measurement,selected:{passed:false,worst_drop:6.35,worst_p95_drop:7.21}}};
context.comparisonFixture.jobs[0].output_size=Math.round(originalSize*.7);
vm.runInContext('renderComparison(comparisonFixture,true)',context);
assert.match(get('preview-cards').innerHTML,/La muestra ocupa 30 % menos/);
assert.doesNotMatch(get('preview-cards').innerHTML,/objetivo de calidad|Ver métricas VMAF/);
assert.match(get('preview-cards').innerHTML,/data-preview-apply/);
context.comparisonFixture.jobs[0].output_size=previousOutputSize;
context.fixture.calibration={state:"running",completed:2,total:5,current:"NVIDIA · HDR10",devices:[],results:[]};
vm.runInContext('renderCalibration(fixture)',context);
assert.equal(get('calibrate-gpu').disabled,true);
assert.equal(get('calibration-progress').value,2);
assert.equal(get('calibration-progress').max,5);
assert.equal(get('cancel-calibration').hidden,false);
context.fixture.calibration={state:"completed",completed:5,total:5,current:"Calibración guardada",devices:[
  {gpu_id:"cuda:0",name:"NVIDIA",backend:"nvenc",at:1700000000,anchors:[{}]}],results:[]};
vm.runInContext('renderCalibration(fixture)',context);
assert.match(get('calibration-devices').innerHTML,/Calibrada/);
assert.equal(get('calibration-progress').hidden,true);
delete context.fixture.calibration;
const savedHardwareFixture={gpu:context.fixture.gpu,settings:context.fixture.settings,formLoaded:vm.runInContext('formLoaded',context)};
context.fixture.gpu={ready:true,backends:[{...nvEngine,name:"Quadro P1000"},{...engine,name:"Intel UHD"},{...engine,id:"vaapi",name:"Intel UHD"}]};
context.fixture.settings={...context.fixture.settings,gpu:"auto",backend:"auto",max_parallel:2};
vm.runInContext('formLoaded=false;renderProcessingOptions(fixture.gpu,fixture.settings);formLoaded=true',context);
assert.match(html,/<details[^>]*id="settings-advanced">\s*<summary>Ajustes avanzados<\/summary>/);
assert.doesNotMatch(html,/<details[^>]*id="settings-advanced"[^>]*\bopen\b/);
assert.equal(get('parallel-settings').hidden,false);
assert.equal(get('max_parallel').value,'2');
assert.match(get('max_parallel').innerHTML,/value="0">Automático · Uno por GPU</);
assert.match(get('max_parallel').innerHTML,/>2 vídeos</);
assert.doesNotMatch(get('max_parallel').innerHTML,/>3 vídeos</);
assert.match(get('backend').innerHTML,/Quick Sync/);
assert.match(get('backend').innerHTML,/VAAPI/);
get('backend').value='qsv';
vm.runInContext('renderProcessingOptions(fixture.gpu,fixture.settings)',context);
assert.equal(get('backend').value,'qsv');
assert.equal(get('backend-settings').hidden,false);
get('backend').value='auto';
context.fixture.gpu.backends.splice(1);
vm.runInContext('renderProcessingOptions(fixture.gpu,fixture.settings)',context);
assert.equal(get('parallel-settings').hidden,true);
context.fixture.gpu.backends.push({...engine,name:"Intel UHD"},{...engine,id:"vaapi",name:"Intel UHD"});
context.fixture.calibration={state:"completed",devices:[
  {gpu_id:nvEngine.gpu_id,name:"Quadro P1000",backend:"nvenc",at:1700000000,anchors:[{}]},
  {gpu_id:engine.gpu_id,name:"Intel UHD",backend:"qsv",at:1700000000,anchors:[{}]},
  {gpu_id:engine.gpu_id,name:"Intel UHD",backend:"vaapi",at:1700000000,anchors:[{}]}],
  results:[{device:"Intel UHD",backend:"qsv",label:"SDR",values:{quality:8}},{device:"Intel UHD",backend:"qsv",label:"HDR",values:{quality:4}}]};
vm.runInContext('renderCalibration(fixture)',context);
assert.equal((get('calibration-devices').innerHTML.match(/data-calibrate-device=/g)||[]).length,2);
assert.equal((get('calibration-devices').innerHTML.match(/<strong>Intel UHD<\/strong>/g)||[]).length,1);
assert.match(get('calibration-devices').innerHTML,/>QSV</);
assert.match(get('calibration-devices').innerHTML,/>VAAPI</);
assert.equal(get('calibrate-gpu').hidden,false);
assert.equal((get('calibration-results').innerHTML.match(/Intel UHD · QSV/g)||[]).length,1);
context.fixture.calibration={state:"idle",devices:[],results:[]};
vm.runInContext('renderCalibration(fixture)',context);
assert.equal((get('calibration-devices').innerHTML.match(/Perfil base disponible/g)||[]).length,3);
assert.equal(get('calibration-details').hidden,true);
assert.equal(get('calibrate-gpu').disabled,false);

delete context.fixture.calibration;
context.fixture.gpu=savedHardwareFixture.gpu;
context.fixture.settings=savedHardwareFixture.settings;
vm.runInContext('formLoaded='+savedHardwareFixture.formLoaded,context);
console.log('Settings UI: advanced controls collapsed, physical GPU concurrency and grouped calibration — PASS');
console.log('Calibration UI: progress, device summary, fixed metrics and neutral negligible savings — PASS');


context.bypassedProfile={perceptual_skipped:{source_width:1920,source_height:1080,screen_width:3840,screen_height:2160}};
assert.equal(vm.runInContext('comparisonQuality(bypassedProfile)',context),"");

context.adaptedPerceptual={perceptual:{selected:{passed:true,score:100.28,reference:108.28,worst_drop:8,worst_p95_drop:8.53,goal_reference:102,goal_worst_drop:3.72,goal_worst_p95_drop:4.25},target_reference_ceiling:102,display_target_score:98,target_drop:4,target_p95_drop:8,scene_count:2,seconds:20}};
const adaptedQuality=vm.runInContext('comparisonQuality(adaptedPerceptual)',context);
assert.match(adaptedQuality,/Dentro del objetivo de calidad/);
assert.match(adaptedQuality,/Objetivo VMAF de la prueba · 98/);
assert.match(adaptedQuality,/Pérdida media frente al original de 8 puntos/);
assert.doesNotMatch(adaptedQuality,/8 puntos en la escena más exigente \(máximo 4\)/);
console.log('Adapted VMAF goal and original loss remain distinct — PASS');
context.qualityWithoutSavings={perceptual:{selected:{passed:false,worst_drop:8.04,worst_p95_drop:11.07},target_drop:7.5,target_p95_drop:11,savings_goal_met:true,candidates:[{passed:true,bytes:101,source_bytes:100}]}};
const qualityWithoutSavings=vm.runInContext('comparisonQuality(qualityWithoutSavings)',context);
assert.match(qualityWithoutSavings,/El ajuste que alcanzó el objetivo ocupaba igual o más que el original/);
assert.match(qualityWithoutSavings,/Por debajo del objetivo de calidad/);

// Each check below runs in its own copy of the interface.
const appSource=fs.readFileSync('hwencoderx/static/app.js','utf8');
function openApp(state,{address}={}) {
  const elements=new Map(), calls=[], listeners={};
  const element=id=>{
    if(!elements.has(id)) elements.set(id,{id,value:'',innerHTML:'',textContent:'',hidden:false,disabled:false,open:false,dataset:{},options:[],
      classes:new Set(),classList:{toggle(name,on){element(id).classes[on?'add':'delete'](name);}},
      listeners:{},addEventListener(name,run){this.listeners[name]=run;},setAttribute(){},removeAttribute(){},focus(){},scrollIntoView(){},
      showModal(){this.open=true;},close(){this.open=false;this.listeners.close?.();}});
    return elements.get(id);
  };
  const app={get:element,calls,listeners,selection:{},replies:{'/jobs/page':{items:[],page:1,page_size:10,total:0,pages:1}},confirmed:[]};
  const context=vm.createContext({AbortController,AbortSignal,TextDecoder,setInterval(){},clearInterval(){},setTimeout(){},clearTimeout(){},console,
    document:{getElementById:element,querySelectorAll:selector=>app.selection[selector]||[],addEventListener(){},hidden:false},
    fetch:async(url,options)=>{
      if(url==='/api/state') return new Promise(()=>{});
      calls.push([options.method,url.replace('/api',''),options.body&&JSON.parse(options.body)]);
      const reply=app.replies[url.replace('/api','').split('?')[0]];
      return typeof reply==='function'?reply(options):{ok:true,status:200,json:async()=>reply??{}};
    }});
  context.window={confirm:message=>{app.confirmed.push(message);return app.accept!==false;}};
  if(address!==undefined) Object.assign(context,{location:{hash:address},
    history:{pushState(_,__,hash){context.location.hash=hash;}},addEventListener(name,run){listeners[name]=run;}});
  vm.runInContext(appSource,context);
  app.context=context;
  app.run=code=>vm.runInContext(code,context);
  if(state){context.initial=state;app.run('state=initial;polling=true');}
  return app;
}
const baseSettings={backend:'auto',gpu:'auto',gpus:[],max_parallel:0,operation:'convert',codec:'hevc',container:'mkv',color:'sdr',resolution:'original',quality:23,quality_mode:'balanced',limit_mode:'none'};
const multi=(slots,extra={})=>({settings:{...baseSettings},routing:{fallback:'default',rules:[]},jobs:[],job_counts:{},version:'4.0.0',paths:{input:'/input',output:'/output'},
  gpu_slots:slots.map(([gpu_id,name,state='idle',job_id=null,reason=''])=>({gpu_id,name,vendor:'NVIDIA',state,job_id,reason})),queue:{paused:false,waiting:''},
  gpu:{ready:true,checked_at:1,processes:[],libplacebo:true,hardware:{devices:slots.map(([id,name])=>({pci_bus:id.slice(4),device:'/dev/dri/renderD128',vendor:'NVIDIA',name,driver:'nvidia'}))},
    backends:slots.map(([gpu_id,name])=>({id:'nvenc',gpu_id,name,codecs:['hevc','h264']}))},...extra});
const A='pci:0000:01:00.0',B='pci:0000:02:00.0',C='pci:0000:03:00.0';
const twins=[[A,'GeForce RTX 3060'],[B,'GeForce RTX 3060'],[C,'Arc A380']];
const film=(id,state,extra={})=>({id,source:id+'.mkv',state,progress:10,input_size:1e9,output_size:0,kind:'full',settings:baseSettings,info:{codec:'h264',hdr:'SDR'},...extra});
const settled=()=>new Promise(resolve=>setImmediate(resolve));

async function check(name,run){await run();console.log(name+' — PASS');}
let finished=false;
process.on('exit',()=>{if(!finished){console.error('Some interface checks did not finish');process.exitCode=1;}});
(async()=>{
  await check('GPU cards: twins carry their address and every card has its state and switch',()=>{
    const app=openApp(multi([[A,'GeForce RTX 3060','busy','one'],[B,'GeForce RTX 3060','disabled'],[C,'Arc A380','unavailable',null,'No responde']],
      {jobs:[film('one','running',{gpu_id:A,gpu_name:'GeForce RTX 3060',backend:'nvenc'})]}));
    app.run('renderGPU(state.gpu,state.settings)');
    const cards=app.get('gpu-selector').innerHTML.split('<article').slice(1);
    assert.equal(cards.length,3);
    assert.match(cards[0],/GeForce RTX 3060 · PCI 01:00\.0/);assert.match(cards[0],/Convirtiendo/);assert.match(cards[0],/one\.mkv/);assert.match(cards[0],/data-gpu-enabled="[^"]+"[^>]*checked/);
    assert.match(cards[1],/GeForce RTX 3060 · PCI 02:00\.0/);assert.match(cards[1],/Reservada/);assert.doesNotMatch(cards[1],/checked/);
    assert.match(cards[2],/<b>Arc A380<\/b>/);assert.match(cards[2],/No disponible/);assert.match(cards[2],/No responde/);
    assert.equal(app.get('gpu-parallel-note').textContent,'Se convierte un vídeo a la vez.');
    app.run('renderPerformance(state)');
    const slots=app.get('performance-slots').innerHTML.split('<article').slice(1);
    assert.equal(app.get('performance-slot-count').textContent,'1 / 1 plazas activas');
    assert.match(slots[1],/slot-state">Reservada/);assert.match(slots[2],/slot-state">No disponible/);
  });

  await check('GPU switch: reserving a card keeps the state the server returns, and a refusal restores it',async()=>{
    const app=openApp(multi(twins));
    app.replies['/gpu/enabled']={disabled_gpus:[B]};
    const box={checked:false,dataset:{gpuEnabled:B}};
    await app.get('gpu-selector').onchange({target:box});
    assert.deepEqual(app.calls,[['PUT','/gpu/enabled',{gpu_id:B,enabled:false}]]);
    assert.equal(app.run(`gpuDisabled("${B}")`),true);
    assert.equal(app.run('enabledEngines(state.gpu.backends).length'),2);
    app.replies['/gpu/enabled']=()=>({ok:false,status:409,json:async()=>({detail:'No se pudo guardar'})});
    box.checked=true;await app.get('gpu-selector').onchange({target:box});
    assert.equal(box.checked,false);assert.equal(app.get('toast').textContent,'No se pudo guardar');
  });

  await check('Simultaneous videos: automatic follows the enabled cards and a limit caps them',async()=>{
    const app=openApp(multi(twins));
    app.run('formLoaded=false;renderProcessingOptions(state.gpu,state.settings)');
    assert.equal(app.get('max_parallel').value,'0');
    assert.equal((app.get('max_parallel').innerHTML.match(/<option /g)||[]).length,4);
    assert.equal(app.run('gpuUsage()'),'Se convierten hasta 3 vídeos a la vez.');
    app.run('state.settings.max_parallel=2');
    assert.equal(app.run('gpuUsage()'),'Se convierten hasta 2 vídeos a la vez.');
    app.run(`state.settings.max_parallel=0;state.settings.gpus=["${C}"]`);
    assert.equal(app.run('gpuUsage()'),'Se convierte un vídeo a la vez.');
    app.run(`state.settings.gpus=[];state.disabled_gpus=["${A}","${B}","${C}"]`);
    assert.match(app.run('gpuUsage()'),/Todas las GPU están reservadas/);
    app.replies['/settings']=options=>({ok:true,status:200,json:async()=>JSON.parse(options.body)});
    app.get('max_parallel').value='0';await app.get('max_parallel').onchange();
    assert.equal(app.calls[0][2].max_parallel,0);assert.equal(app.run('state.settings.max_parallel'),0);
    const single=openApp(multi([[A,'GeForce RTX 3060']]));
    single.run('renderProcessingOptions(state.gpu,state.settings)');
    assert.equal(single.get('parallel-settings').hidden,true);assert.equal(single.get('profile-gpus').hidden,true);
  });

  await check('Profile GPUs: one or several cards are loaded, saved and required when choosing',()=>{
    const app=openApp(multi(twins));
    const load=settings=>{app.context.profile={...baseSettings,...settings};app.run('chosenGpus=new Set(profileGpus(profile));$("gpu_mode").value=chosenGpus.size?"choose":"auto";renderGpuChoices()');};
    const saved=()=>{const s=app.run('conversionSettings()');return [[...s.gpus],s.gpu];};
    app.get('operation').value='convert';
    load({gpus:[A,C]});
    assert.equal((app.get('gpu-choices').innerHTML.match(/data-gpu-choice/g)||[]).length,3);
    assert.deepEqual(saved(),[[A,C],'auto']);
    assert.deepEqual([...app.run('preferredPool()')].map(e=>e.gpu_id),[A,C]);
    app.get('profile-gpus').oninput({target:{dataset:{gpuChoice:''},value:C,checked:false}});
    assert.deepEqual(saved(),[[A],A]);
    app.get('profile-gpus').oninput({target:{dataset:{gpuChoice:''},value:A,checked:false}});
    assert.equal(app.get('gpu-mode-help').textContent,'Marca al menos una GPU.');
    assert.throws(()=>app.run('validateProfileChoice()'),/Marca al menos una GPU o elige Automático/);
    load({});assert.deepEqual(saved(),[[],'auto']);
    // Profiles saved with a single GPU keep it, even if the card is missing.
    load({gpu:'pci:0000:09:00.0',gpus:undefined});assert.deepEqual(saved(),[['pci:0000:09:00.0'],'pci:0000:09:00.0']);
    assert.match(app.get('gpu-choices').innerHTML,/0000:09:00\.0<\/span><small>No disponible/);
    app.get('operation').value='copy';app.run('syncOperation()');assert.equal(app.get('profile-gpus').hidden,true);
    app.get('operation').value='convert';app.run('syncOperation()');assert.equal(app.get('profile-gpus').hidden,false);
    assert.match(app.run(`ruleSummary({...profile,gpus:["${B}"]}).action`),/GPU: GeForce RTX 3060 · PCI 02:00\.0/);
  });

  await check('Activity: each running video shows its GPU',()=>{
    const jobs=[film('one','running',{gpu_id:A,gpu_name:'GeForce RTX 3060',backend:'nvenc'}),film('two','running',{gpu_id:B,gpu_name:'GeForce RTX 3060',backend:'nvenc'}),film('three','queued')];
    const app=openApp(multi([[A,'GeForce RTX 3060','busy','one'],[B,'GeForce RTX 3060','busy','two']],{jobs,job_counts:{running:2,queued:1}}));
    app.run('renderJobs()');
    const rows=app.get('jobs').innerHTML.split('<article').slice(1);
    assert.match(rows[0],/class="job-gpu".*PCI 01:00\.0/s);assert.match(rows[1],/class="job-gpu".*PCI 02:00\.0/s);assert.doesNotMatch(rows[2],/job-gpu/);
  });

  await check('Queue: pause, waiting reason, confirmed cancellation and retry',async()=>{
    const app=openApp(multi(twins,{jobs:[film('one','queued')],job_counts:{queued:3,failed:2,interrupted:1,cancelled:4}}));
    app.run('renderQueue()');
    assert.equal(app.get('queue-notice').hidden,true);
    assert.equal(app.get('queue-cancel').textContent,'Cancelar en cola (3)');assert.equal(app.get('queue-retry').hidden,true);
    await app.get('queue-pause').onclick();assert.equal(app.calls.at(-1)[1],'/queue/pause');
    app.run('state.queue={paused:true,waiting:""};renderQueue()');
    assert.equal(app.get('queue-pause').textContent,'Reanudar cola');assert.equal(app.get('queue-notice').hidden,false);
    await app.get('queue-pause').onclick();assert.equal(app.calls.at(-1)[1],'/queue/resume');
    app.run('state.queue={paused:false,waiting:"Falta espacio en la carpeta de salida."};renderQueue()');
    assert.equal(app.get('queue-notice-text').textContent,'Falta espacio en la carpeta de salida.');
    assert.equal(app.get('queue-notice-title').textContent,'La cola está esperando.');
    app.run('state.job_counts.running=1;renderQueue();delete state.job_counts.running');
    assert.equal(app.get('queue-notice-title').textContent,'Hay vídeos en espera.');
    const before=app.calls.length;app.accept=false;await app.get('queue-cancel').onclick();
    assert.match(app.confirmed[0],/los 3 vídeos/);assert.equal(app.calls.length,before);
    app.accept=true;app.replies['/queue/cancel']={cancelled:3};await app.get('queue-cancel').onclick();
    assert.equal(app.calls.at(-1)[1],'/queue/cancel');assert.equal(app.get('toast').textContent,'3 vídeos retirados de la cola');
    app.run('filter="failed";renderQueue()');
    assert.equal(app.get('queue-retry').textContent,'Reintentar fallidos (3)');assert.equal(app.get('queue-pause').hidden,true);
    app.replies['/queue/retry']={retried:3};await app.get('queue-retry').onclick();
    assert.equal(app.calls.at(-1)[1],'/queue/retry');assert.equal(app.get('toast').textContent,'3 vídeos vuelven a la cola');
    assert.equal(app.get('queue-restore').hidden,false);assert.equal(app.get('queue-restore').textContent,'Volver a poner en cola (4)');
    app.replies['/queue/restore']={restored:1};await app.get('queue-restore').onclick();
    assert.equal(app.calls.at(-1)[1],'/queue/restore');assert.equal(app.get('toast').textContent,'1 vídeo vuelve a la cola');
    app.run('state.job_counts={failed:1};renderQueue()');assert.equal(app.get('queue-restore').hidden,true);
  });

  await check('Sign-in: a session the browser does not keep is explained',async()=>{
    const app=openApp();
    app.run('polling=false');
    app.context.fetch=async url=>({ok:url==='/api/login',status:url==='/api/login'?200:401,json:async()=>({})});
    await app.get('login-form').onsubmit({preventDefault(){},currentTarget:{querySelector:()=>({disabled:false})}});
    assert.equal(app.get('login-dialog').open,true);assert.match(app.get('login-error').textContent,/no ha guardado la sesión/);
  });

  await check('Folder scan: files and profiles are shown before anything is queued',async()=>{
    const app=openApp(multi(twins,{routing:{fallback:'skip',rules:[{id:'a',name:'Películas <4K>',enabled:true,settings:baseSettings},{id:'b',name:'Apagada',enabled:false,settings:baseSettings}]}}));
    let aborted=false;
    const stream=total=>options=>{
      options.signal.addEventListener('abort',()=>{aborted=true;});
      let sent=false;
      return {ok:true,status:200,body:{getReader:()=>({read:async()=>sent?new Promise(()=>{}):(sent=true,{done:false,value:Buffer.from(JSON.stringify({processed:0,total,file:null})+'\n')})})}};
    };
    app.replies['/files/stream']=stream(1384);
    await app.get('scan').onclick();
    assert.equal(app.get('scan-dialog').open,true);assert.equal(aborted,true,'Counting must not analyse the whole folder');
    assert.equal(app.get('scan-total').textContent,'Se examinarán 1384 archivos.');
    assert.match(app.get('scan-profiles').innerHTML,/Películas &lt;4K&gt;/);assert.doesNotMatch(app.get('scan-profiles').innerHTML,/Apagada|Perfil predeterminado/);
    assert.match(app.get('scan-fallback').textContent,/se omiten/);
    assert.ok(!app.calls.some(([,path])=>path==='/scan'));
    app.replies['/scan']={added:2,skipped:1,errors:[]};
    await app.get('scan-start').onclick();
    assert.ok(app.calls.some(([,path])=>path==='/scan'));assert.equal(app.get('scan-dialog').open,false);
    app.replies['/files/stream']=stream(0);await app.get('scan').onclick();
    assert.equal(app.get('scan-start').disabled,true);
    app.run('state.routing.rules=[]');app.replies['/files/stream']=stream(5);await app.get('scan').onclick();
    assert.equal(app.get('scan-start').disabled,true);assert.match(app.get('scan-fallback').textContent,/No hay reglas activas/);
  });

  await check('New installation: a single video is the main action and samples are not completed videos',()=>{
    const app=openApp(multi(twins,{library_summary:{count:0}}));
    app.run('renderState()');
    assert.ok(app.get('scan').classes.has('secondary'));assert.ok(!app.get('scan').classes.has('primary'));
    assert.match(app.get('jobs').innerHTML,/class="button primary"[^>]*data-open-files/);assert.equal(app.get('queue-pause').hidden,true);
    app.run('state.job_counts={completed:4};state.library_summary.count=3;renderState()');
    assert.ok(app.get('scan').classes.has('primary'));assert.equal(app.get('stat-completed').textContent,3);
  });

  await check('Files: a skipped video keeps its reason and can be tried again',()=>{
    const app=openApp(multi(twins));
    app.context.inventory=[{path:'Serie.mkv',size:1e9,stable:true,excluded:false,completed_count:0,details:{},job:film('s','skipped',{detail:'Omitido: la salida ocupa más que el original.'})}];
    app.run('files=inventory;filesUpdatedAt="10:00";$("file-filter").value="excluded";renderFiles();renderFilesSummary()');
    const row=app.get('files-list').innerHTML;
    assert.match(row,/job-badge skipped">Omitido/);assert.match(row,/la salida ocupa más que el original/);
    assert.match(row,/data-enqueue="Serie\.mkv" >Intentar de nuevo</);
    assert.match(app.get('files-status').textContent,/0 disponibles/);
    app.run('$("file-filter").value="pending";renderFiles()');assert.doesNotMatch(app.get('files-list').innerHTML,/Serie\.mkv/);
  });

  await check('Comparison: starts at 25 % with the matching rule and the GPUs of that rule',async()=>{
    const app=openApp(multi(twins));
    app.run('previewVariants=profiles=>{shown=profiles[0];};syncPreviewVariants=()=>{}');
    app.context.shown=null;
    // A range input clamps its value to the current limits.
    const slider=app.get('preview-start');let position=0;slider.max='0';
    Object.defineProperty(slider,'value',{get:()=>String(position),set:v=>{position=Math.min(Number(v),Number(slider.max));}});
    app.get('preview-duration').options=[{value:'3'},{value:'5'},{value:'10'},{value:'15'}];
    app.replies['/preview-source']={duration:7200,width:1920,height:1080,codec:'h264',hdr:'SDR',rule_name:'Películas',profile:{...baseSettings,gpus:[A,B],quality_mode:'quality'}};
    await app.run('openPreview("Film.mkv")');
    assert.equal(slider.value,'1800');
    assert.equal(app.context.shown.quality_mode,'quality');assert.deepEqual([...app.context.shown.gpus],[A,B]);
    assert.equal(app.get('preview-origin').textContent,'Ajustes de la regla Películas');
    app.run(`state.disabled_gpus=["${A}","${B}","${C}"]`);
    await assert.rejects(app.run('openPreview("Film.mkv")'),/Todas las GPU están reservadas/);
  });

  await check('Rule conditions: every box of a group can be marked or cleared at once',()=>{
    const app=openApp(multi(twins));
    const boxes=[true,false].map(checked=>({checked,parentElement:{}}));
    app.selection['[data-rule="input_codecs"]']=boxes;
    const press=value=>app.get('profile-form').onclick({target:{closest:()=>({value,dataset:{ruleSelect:'input_codecs'}})}});
    press('none');assert.ok(boxes.every(box=>!box.checked));
    press('all');assert.ok(boxes.every(box=>box.checked));
    for(const group of ['input_extensions','input_codecs','input_ranges']) assert.equal((html.match(new RegExp(`data-rule-select="${group}"`,'g'))||[]).length,2);
  });

  await check('Address: the section survives a reload and the browser buttons',()=>{
    const app=openApp(null,{address:'#gpu'});
    assert.equal(app.run('currentView'),'gpu');
    app.run('show("settings")');assert.equal(app.context.location.hash,'#settings');
    app.context.location.hash='#profile';app.listeners.popstate();
    assert.equal(app.run('currentView'),'profile');
    app.context.location.hash='#constructor';app.listeners.popstate();
    assert.equal(app.run('currentView'),'activity');
  });

  await check('Phone menu and local time',()=>{
    const css=fs.readFileSync('hwencoderx/static/style.css','utf8');
    assert.match(css,/\.sidebar nav \{\s*display: grid;\s*grid-template-columns: repeat\(3, minmax\(0, 1fr\)\);/);
    assert.ok(!appSource.includes('Europe/'),'Times follow the browser time zone');
  });

  // Loads the translator with a set of texts and a browser language.
  async function openTranslator(messages,languages=['de-DE']) {
    const element=extra=>({textContent:'',lang:'',value:'',setAttribute(){},focus(){},...extra});
    const options=['en','de','es'].map(lang=>element({lang,textContent:lang}));
    const signIn=element({choices:[],add(option){this.choices.push(option.value);}});
    const nodes={'language-select':element(),'language-name':element(),'language-menu':element({querySelectorAll:()=>options}),'login-language':signIn};
    const requests=[],window={dispatchEvent(){}};
    const context=vm.createContext({window,Event,Node:{},NodeFilter:{},localStorage:{getItem:()=>null,setItem(){}},navigator:{languages},
      Option:function(textContent,value){return {textContent,value};},
      MutationObserver:class{observe(){}disconnect(){}takeRecords(){return [];}},
      document:{title:'',documentElement:{lang:'es'},body:{},addEventListener(){},getElementById:id=>nodes[id],querySelector:()=>({content:''})},
      fetch:async url=>{requests.push(url);return {ok:true,json:async()=>messages};}});
    vm.runInContext(fs.readFileSync('hwencoderx/static/i18n.js','utf8'),context);
    await settled();await settled();
    return {translate:window.hxTranslate,document:context.document,signIn,requests};
  }

  await check('Translation: short templates only accept figures and the longest template wins',async()=>{
    const {translate}=await openTranslator({'{v1} de {v2}':'{v1} von {v2}','{v1} canales':'{v1} Kanäle','Regla: {v1}':'Rule: {v1}',
      'Se convierten hasta {v1} vídeos a la vez.':'Bis zu {v1} Videos gleichzeitig.','Se convierten {v1}':'WRONG {v1}','En cola':'Wartend','Estado: {v1}':'Status: {v1}',
      'A &amp; B':'A &amp; C'});
    assert.equal(translate('10 de 25'),'10 von 25');
    assert.equal(translate('Copia de seguridad'),'Copia de seguridad');
    assert.equal(translate('6 canales'),'6 Kanäle');assert.equal(translate('No hay canales'),'No hay canales');
    assert.equal(translate('Se convierten hasta 3 vídeos a la vez.'),'Bis zu 3 Videos gleichzeitig.');
    assert.equal(translate('Estado: En cola'),'Status: Wartend');
    assert.equal(translate('6 canales · En cola'),'6 Kanäle · Wartend');
    assert.equal(translate('A & B'),'A & C');
  });

  await check('Sign-in: unsupported browsers start in English and the window has its own selector',async()=>{
    const dutch=await openTranslator({},['nl-NL']);
    assert.match(dutch.requests[0],/\/locales\/en\.json/);assert.equal(dutch.document.documentElement.lang,'en');
    assert.deepEqual(dutch.signIn.choices,['en','de','es']);assert.equal(dutch.signIn.value,'en');
    dutch.signIn.value='de';dutch.signIn.onchange();await settled();await settled();
    assert.equal(dutch.document.documentElement.lang,'de');
    const login=html.match(/<dialog id="login-dialog"[\s\S]*?<\/dialog>/)[0];
    assert.match(login,/id="login-language"/);assert.match(login,/el usuario es admin/);
  });
  finished=true;
})().catch(error=>{console.error(error);process.exitCode=1;});
