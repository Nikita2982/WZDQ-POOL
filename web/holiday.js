'use strict';
(()=>{
  const canvas=document.getElementById('holiday-snow');
  const context=canvas?.getContext('2d',{alpha:true});
  if(!canvas||!context)return;

  const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
  let width=0,height=0,scale=1,flakes=[],frameId=0,lastFrame=0;
  const random=(min,max)=>min+Math.random()*(max-min);

  function createFlakes(){
    const count=window.innerWidth<600?11:18;
    flakes=Array.from({length:count},()=>({
      x:random(0,width),y:random(0,height),radius:random(1,2.4),
      speed:random(10,25),drift:random(-5,5),phase:random(0,Math.PI*2),
      alpha:random(.28,.62)
    }));
  }
  function resize(){
    width=window.innerWidth;height=window.innerHeight;scale=Math.min(window.devicePixelRatio||1,1.5);
    canvas.width=Math.round(width*scale);canvas.height=Math.round(height*scale);
    context.setTransform(scale,0,0,scale,0,0);createFlakes();draw(0);
  }
  function draw(elapsed){
    context.clearRect(0,0,width,height);
    for(const flake of flakes){
      const sway=Math.sin(elapsed/1100+flake.phase)*5;
      context.beginPath();context.arc(flake.x+sway,flake.y,flake.radius,0,Math.PI*2);
      context.fillStyle=`rgba(231,246,255,${flake.alpha})`;context.fill();
    }
  }
  function animate(now){
    frameId=0;
    if(document.hidden||reducedMotion.matches)return;
    if(now-lastFrame>=40){
      const elapsed=lastFrame?Math.min((now-lastFrame)/1000,.08):0;lastFrame=now;
      for(const flake of flakes){
        flake.y+=flake.speed*elapsed;flake.x+=flake.drift*elapsed;
        if(flake.y>height+4){flake.y=-4;flake.x=random(0,width);}
        if(flake.x<-5)flake.x=width+5;else if(flake.x>width+5)flake.x=-5;
      }
      draw(now);
    }
    frameId=requestAnimationFrame(animate);
  }
  function start(){
    if(frameId)cancelAnimationFrame(frameId);
    frameId=0;lastFrame=0;
    if(!document.hidden&&!reducedMotion.matches)frameId=requestAnimationFrame(animate);
    else draw(0);
  }
  resize();start();
  window.addEventListener('resize',resize,{passive:true});
  document.addEventListener('visibilitychange',start);
  reducedMotion.addEventListener?.('change',start);
})();
