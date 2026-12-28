let frame,drag;
function view(box){
  frame=box;
  svg.setAttribute('viewBox',box.join(' '));
  const scale=Math.min(svg.clientWidth/box[2],svg.clientHeight/box[3]);
  svg.classList.toggle('small',scale<.035);
  svg.style.setProperty('--font',Math.min(270,15/scale)+'px');
}
function fit(node){
  const {x,y,width:w,height:h}=node.getBBox(), m=Math.max(w,h)*.045+200;
  view([x-m,y-m,w+2*m,h+2*m]);
}
function zoom(f,x=frame[0]+frame[2]/2,y=frame[1]+frame[3]/2){
  view([x+(frame[0]-x)*f,y+(frame[1]-y)*f,frame[2]*f,frame[3]*f]);
}
function point(e){
  return new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
}
svg.onwheel=e=>{
  e.preventDefault(); const p=point(e); zoom(e.deltaY<0?.8:1.25,p.x,p.y);
};
svg.onpointerdown=e=>{
  if(e.target.closest('.mark'))return;
  svg.setPointerCapture(e.pointerId); drag=point(e);
};
svg.onpointermove=e=>{
  if(!drag)return;
  const p=point(e); view([frame[0]+drag.x-p.x,frame[1]+drag.y-p.y,...frame.slice(2)]);
};
svg.onlostpointercapture=()=>drag=null;
$('#plus').onclick=()=>zoom(.7);
$('#minus').onclick=()=>zoom(1/.7);
$('#fit').onclick=()=>fit(svg);
