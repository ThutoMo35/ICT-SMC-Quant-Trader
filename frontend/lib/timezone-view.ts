/** Strict user-facing preference projection. Detection is never an override. */
export const DEFAULT_DISPLAY_ZONE="Africa/Gaborone";
export type TimezoneView={display_zone:string;source:"default"|"user_selected";updated_at_utc:string|null;default_display_zone:"Africa/Gaborone";utc_offset:string;display_now:string;observed_at_utc:string;host_offset_hint:string|null;locked_until_user_change:true;risk_policy_timezone:"Africa/Gaborone";execution_authorized:false};
const offset=(v:unknown):v is string=>typeof v==="string"&&/^[+-](?:[01]\d|2[0-3]):[0-5]\d$/.test(v);
const utc=(v:unknown):v is string=>typeof v==="string"&&/[+]00:00$|Z$/.test(v)&&Number.isFinite(Date.parse(v));
export function projectTimezone(raw:unknown):TimezoneView{
 const d=raw as TimezoneView;
 if(!d||typeof d!=="object"||d.default_display_zone!==DEFAULT_DISPLAY_ZONE||
    d.locked_until_user_change!==true||d.execution_authorized!==false||d.risk_policy_timezone!==DEFAULT_DISPLAY_ZONE||
    !["default","user_selected"].includes(d.source)||typeof d.display_zone!=="string"||d.display_zone.length>128||
    !/^[A-Za-z0-9_+\-]+(?:\/[A-Za-z0-9_+\-]+)*$/.test(d.display_zone)||
    !offset(d.utc_offset)||!utc(d.observed_at_utc)||typeof d.display_now!=="string"||!Number.isFinite(Date.parse(d.display_now))||
    Date.parse(d.display_now)!==Date.parse(d.observed_at_utc)||!d.display_now.endsWith(d.utc_offset)||
    (d.host_offset_hint!==null&&!offset(d.host_offset_hint))||
    (d.source==="default"?(d.updated_at_utc!==null||d.display_zone!==DEFAULT_DISPLAY_ZONE):!utc(d.updated_at_utc)))throw Error("Invalid display timezone evidence");
 return {display_zone:d.display_zone,source:d.source,updated_at_utc:d.updated_at_utc,default_display_zone:DEFAULT_DISPLAY_ZONE,
   utc_offset:d.utc_offset,display_now:d.display_now,observed_at_utc:d.observed_at_utc,host_offset_hint:d.host_offset_hint,
   locked_until_user_change:true,risk_policy_timezone:DEFAULT_DISPLAY_ZONE,execution_authorized:false};
}
export function detectedDeviceTimezone():{zone:string|null;offset:string|null}{
 try{
  const zone=Intl.DateTimeFormat().resolvedOptions().timeZone||null;
  const m=-new Date().getTimezoneOffset();
  if(!Number.isFinite(m))return {zone,offset:null};
  const h=Math.abs(m);
  return {zone,offset:(m>=0?"+":"-")+String(Math.floor(h/60)).padStart(2,"0")+":"+String(h%60).padStart(2,"0")};
 }catch{return {zone:null,offset:null};}
}
/** Convert only timestamps already verified as UTC. Never apply to raw broker clocks. */
export function formatVerifiedUtc(value:string,zone:string|null):string{
 if(!zone||!utc(value))return value;
 try{return new Intl.DateTimeFormat("en-GB",{timeZone:zone,year:"numeric",month:"short",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23",timeZoneName:"shortOffset"}).format(new Date(value));}
 catch{return value;}
}
