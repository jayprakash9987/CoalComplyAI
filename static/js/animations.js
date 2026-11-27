(function(){
  const prefersReducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function initStaggeredEntrances(){
    const items = document.querySelectorAll(".gsap-stagger");
    if(!items.length) return;
    if(prefersReducedMotion || typeof gsap==="undefined"){items.forEach(el=>{el.style.opacity="1";el.style.transform="none"});return}
    gsap.fromTo(items,{opacity:0,y:18},{opacity:1,y:0,duration:0.6,stagger:0.06,ease:"power3.out",clearProps:"transform"});
  }
  function animateCountUp(el,targetValue,decimals=0,suffix=""){
    if(!el) return;
    const numericTarget = Number(targetValue);
    if(Number.isNaN(numericTarget)){el.textContent=`${targetValue}${suffix}`;return}
    if(prefersReducedMotion||typeof gsap==="undefined"){el.textContent=`${numericTarget.toFixed(decimals)}${suffix}`;return}
    const currentText=el.textContent.replace(/[^0-9.-]/g,"");
    const startVal=currentText?Number(currentText):0;
    const proxy={val:Number.isNaN(startVal)?0:startVal};
    gsap.to(proxy,{val:numericTarget,duration:0.85,ease:"power2.out",onUpdate:function(){el.textContent=`${proxy.val.toFixed(decimals)}${suffix}`}});
  }
  function initInitialCounters(){
    document.querySelectorAll("[data-count-up]").forEach(el=>{
      const target=parseFloat(el.dataset.countUp||"0");
      const decimals=parseInt(el.dataset.decimals||"0",10);
      const suffix=el.dataset.suffix||"";
      el.textContent=`${(0).toFixed(decimals)}${suffix}`;
      animateCountUp(el,target,decimals,suffix);
    });
  }
  function init3DTiltCards(){
    if(prefersReducedMotion) return;
    document.querySelectorAll(".tilt-card").forEach(card=>{
      card.addEventListener("mousemove",e=>{
        const rect=card.getBoundingClientRect();
        const x=e.clientX-rect.left,y=e.clientY-rect.top;
        card.style.setProperty("--mouse-x",`${(x/rect.width)*100}%`);
        card.style.setProperty("--mouse-y",`${(y/rect.height)*100}%`);
        const rotateY=((x/rect.width)-0.5)*8,rotateX=((y/rect.height)-0.5)*-8;
        card.style.transform=`perspective(1000px) rotateX(${rotateX.toFixed(2)}deg) rotateY(${rotateY.toFixed(2)}deg) translateZ(2px)`;
      });
      card.addEventListener("mouseleave",()=>{card.style.transform="perspective(1000px) rotateX(0deg) rotateY(0deg) translateZ(0px)"});
    });
  }
  function getCsrfToken(){
    const meta=document.querySelector('meta[name="csrf-token"]');
    if(meta&&meta.content&&meta.content!=="NOTPROVIDED") return meta.content;
    const match=document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match?decodeURIComponent(match[1]):"";
  }
  async function handleUnauthenticatedResponse(response){
    if(response.status!==401&&response.status!==403) return false;
    let payload={};
    try{payload=await response.clone().json()}catch(e){}
    if(response.status===401||payload.detail==="Authentication credentials were not provided."){
      const next=window.location.pathname+window.location.search;
      window.location.assign(`/login/?next=${encodeURIComponent(next)}`);
      return true;
    }
    return false;
  }
  window.MineAuth={handleUnauthenticatedResponse};
  window.MineAnimations={animateCountUp,init3DTiltCards,getCsrfToken,prefersReducedMotion};
  document.addEventListener("DOMContentLoaded",()=>{initStaggeredEntrances();initInitialCounters();init3DTiltCards()});
})();
