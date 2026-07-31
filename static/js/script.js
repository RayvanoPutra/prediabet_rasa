const DATA=[{nama:'Lari',sub:'Sprint',ikon:'ti-run',level:6,kal:{50:850,60:1020,70:1190,80:1360,90:1530,100:1700,120:2040}},{nama:'Yoga',sub:'Power',ikon:'ti-yoga',level:2,kal:{50:128,60:154,70:179,80:205,90:230,100:256,120:307}}];
const LEVEL=['Semua','Sangat rendah','Rendah','Sedang','Tinggi','Sangat tinggi','Intens'];
let berat=70,filter=null;
const chips=document.getElementById('chips');
chips.innerHTML='<button class="active">Semua</button>'+LEVEL.slice(1).map((x,i)=>`<button data-l="${i+1}">${x}</button>`).join('');
chips.onclick=e=>{if(e.target.tagName!='BUTTON')return;document.querySelectorAll('#chips button').forEach(b=>b.classList.remove('active'));e.target.classList.add('active');filter=e.target.dataset.l?parseInt(e.target.dataset.l):null;render();}
document.getElementById('berat').oninput=e=>{berat=parseInt(e.target.value);beratOut.textContent=berat+' kg';render();}
search.oninput=render;
function render(){let q=search.value.toLowerCase();grid.innerHTML=DATA.filter(x=>(!filter||x.level==filter)&&x.nama.toLowerCase().includes(q)).map(a=>`<div class="card"><h3><i class="ti ${a.ikon}"></i> ${a.nama}</h3><p>${a.sub}</p><h2>${a.kal[berat]} kkal</h2></div>`).join('')||'<p>Tidak ada data</p>';}
render();