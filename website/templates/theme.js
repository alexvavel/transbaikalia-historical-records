// Set the stylesheet's media before the first paint. With no script it follows the device.
;(()=>{
 const key='transbaikalia-historical-records.theme'
 const sheet=document.getElementById('dark-palette')
 const auto=sheet.media
 let picker
 function apply(mode){
  sheet.media=mode==='dark'?'screen':mode==='light'?'not all':auto
  if(picker){
   picker.value=mode
   picker.title='Тема оформления · '+picker.selectedOptions[0].textContent
  }
 }
 function restore(){
  let mode
  try{mode=localStorage.getItem(key)}catch{}
  apply(mode==='dark'||mode==='light'?mode:'auto')
 }
 restore()
 document.addEventListener('DOMContentLoaded',()=>{
  picker=document.getElementById('theme')
  restore()
  picker.parentElement.hidden=false
  picker.addEventListener('change',()=>{
   const mode=picker.value
   apply(mode)
   try{
    if(mode==='auto')localStorage.removeItem(key)
    else localStorage.setItem(key,mode)
   }catch{} // Manual switching still works when storage is unavailable.
  })
 })
 window.addEventListener('storage',event=>{if(event.key===key||event.key===null)restore()})
 window.addEventListener('pageshow',restore)
})()
