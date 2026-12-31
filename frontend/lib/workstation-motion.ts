"use client";
import {useEffect,useRef,useState} from "react";

const KEY="ictsmc.apex.motion.v1";

// Visual preference only: never gate backend polling, authorization or task state.
// Start static until the device preference and visibility have actually been read.
export function useWorkstationMotion(){
 const networkRef=useRef<HTMLElement>(null);
 const [calm,setCalm]=useState(false),[systemReduced,setSystemReduced]=useState(true);
 const [visible,setVisible]=useState(false),[inView,setInView]=useState(false);
 useEffect(()=>{
  const mq=window.matchMedia("(prefers-reduced-motion: reduce)");
  const syncMotion=()=>setSystemReduced(mq.matches);
  const syncVisibility=()=>setVisible(!document.hidden);
  try{setCalm(window.localStorage.getItem(KEY)==="calm");}catch{/* storage unavailable: session choice still works */}
  syncMotion();syncVisibility();
  mq.addEventListener("change",syncMotion);
  document.addEventListener("visibilitychange",syncVisibility);
  const element=networkRef.current;
  const observer=typeof IntersectionObserver!=="undefined"&&element?new IntersectionObserver(entries=>{
   const entry=entries.find(e=>e.target===element);if(entry)setInView(entry.isIntersecting);
  }):null;
  // Without intersection evidence keep decoration static rather than burn frames.
  if(observer&&element)observer.observe(element);
  return ()=>{mq.removeEventListener("change",syncMotion);document.removeEventListener("visibilitychange",syncVisibility);observer?.disconnect()};
 },[]);
 const toggle=()=>{const next=!calm;setCalm(next);try{window.localStorage.setItem(KEY,next?"calm":"fluid");}catch{/* storage unavailable */}};
 const fluid=!calm&&!systemReduced;
 return {networkRef,calm,systemReduced,fluid,animate:fluid&&visible&&inView,toggle};
}
