document.addEventListener("DOMContentLoaded",()=>{
  document.querySelectorAll(".flash").forEach(el=>{setTimeout(()=>{if(el.parentNode)el.classList.add("fade-out")},5000)});
});

document.querySelectorAll(".theme-toggle").forEach(btn=>btn.addEventListener("click",()=>{
  const root=document.documentElement;
  const next=root.dataset.theme==="dark"?"light":"dark";
  root.dataset.theme=next;
  try{localStorage.setItem("theme",next)}catch(e){}
}));
