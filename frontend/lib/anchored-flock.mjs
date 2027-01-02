// Presentation-only adaptation of Reynolds' separation, alignment and cohesion.
// https://www.red3d.com/cwr/boids/ — no model, market-data or order semantics.
export const FLOCK_LIMITS=Object.freeze({groups:3,perGroup:4,maxOffset:8,maxSpeed:18,maxDt:0.05,maxReturnDt:0.25,neighborRadius:26,separationRadius:9});
const {groups,perGroup,maxOffset,maxSpeed,maxDt,maxReturnDt,neighborRadius,separationRadius}=FLOCK_LIMITS;
const cap=(x,y,max)=>{const d=Math.hypot(x,y);return d>max?[x*max/d,y*max/d]:[x,y]};

export function createAnchoredFlock(nodes,ax,ay){
 const count=Math.min(groups,nodes.length);
 if(!count)return [];
 return Array.from({length:count},(_,g)=>{
  const n=nodes[Math.floor(g*nodes.length/count)];
  const d=Math.hypot(n.x-ax,n.y-ay)||1;
  const ux=(n.x-ax)/d,uy=(n.y-ay)/d;
  const cx=n.x-38*ux,cy=n.y-38*uy;
  return Array.from({length:perGroup},(_,j)=>{
   const a=(j+.5)*Math.PI/2,homeX=cx+6*Math.cos(a),homeY=cy+6*Math.sin(a);
   return {group:g,homeX,homeY,x:homeX,y:homeY,vx:0,vy:0};
  });
 }).flat();
}

export function advanceAnchoredFlock(agents,elapsed,{pointer=null,active=false,phase=0}={}){
 const engaged=active||!!pointer;
 const dt=Number.isFinite(elapsed)?Math.max(0,Math.min(engaged?maxDt:maxReturnDt,elapsed)):0;
 if(!dt)return agents;
 // Under slow rendering, the old single-step 50ms cap discarded most of
 // the time spent returning home. Advance an idle return by bounded stable
 // substeps, painting once per actual frame. Engaged motion still discards
 // long gaps, and lifecycle stop still resets immediately.
 if(!engaged&&dt>maxDt){
  const steps=Math.ceil(dt/maxDt),step=dt/steps;
  let next=agents;
  for(let i=0;i<steps;i++)next=advanceAnchoredFlock(next,step);
  return next;
 }
 return agents.map(a=>{
  if(!engaged&&a.x===a.homeX&&a.y===a.homeY&&a.vx===0&&a.vy===0)return a;
  let fx=(engaged?7:18)*(a.homeX-a.x),fy=(engaged?7:18)*(a.homeY-a.y);
  if(engaged){
   let sx=0,sy=0,vx=0,vy=0,px=0,py=0,n=0;
   for(const b of agents){
    if(a===b||a.group!==b.group)continue;
    const dx=a.x-b.x,dy=a.y-b.y,d=Math.hypot(dx,dy);
    if(d>=neighborRadius)continue;
    n++;vx+=b.vx;vy+=b.vy;px+=b.x;py+=b.y;
    if(d<separationRadius&&d>1e-6){const f=90*(1-d/separationRadius);sx+=f*dx/d;sy+=f*dy/d}
   }
   if(n){
    fx+=sx+2.4*(vx/n-a.vx)+.65*(px/n-a.x);
    fy+=sy+2.4*(vy/n-a.vy)+.65*(py/n-a.y);
   }
   if(active){fx+=7*Math.cos(phase+a.group);fy+=7*Math.sin(phase+a.group)}
   if(pointer){
    const dx=pointer.x-a.x,dy=pointer.y-a.y,d=Math.hypot(dx,dy);
    if(d>0&&d<90){const force=35*(1-d/90);fx+=force*dx/d;fy+=force*dy/d}
   }
  }
  const damping=Math.exp(-(engaged?3.2:7)*dt);
  const [vx,vy]=cap((a.vx+fx*dt)*damping,(a.vy+fy*dt)*damping,maxSpeed);
  const [ox,oy]=cap(a.x+vx*dt-a.homeX,a.y+vy*dt-a.homeY,maxOffset);
  if(!engaged&&Math.hypot(ox,oy)<.08&&Math.hypot(vx,vy)<.15)return {...a,x:a.homeX,y:a.homeY,vx:0,vy:0};
  return {...a,x:a.homeX+ox,y:a.homeY+oy,vx,vy};
 });
}
