// Add only alternatives explicitly written in the source text. Never rewrite its display.
function searchable(value) {
 const extra=[]
 for (const hit of value.matchAll(/[а-яёіѣѳѵ-]*(?:\[[а-яёіѣѳѵ-]+(?: *\/ *[а-яёіѣѳѵ-]+)*\??\][а-яёіѣѳѵ-]*)+/gi)) {
  if (hit[0].startsWith('[') && hit[0].endsWith(']') && !hit[0].includes('][')) continue
  let forms=['']
  for (const m of hit[0].matchAll(/\[([^\]]+)\]|[^\[]+/g)){
   const choices=m[1]?m[1].replace(/\?$/,'').split(/ *\/ */):[m[0]]
   if (choices.length*forms.length>32){forms=[];break}
   forms=forms.flatMap(a=>choices.map(b=>a+b))
  }
  extra.push(...forms)
 }
 return norm(value+' '+extra.join(' '))+(value.includes('?')?' ?':'')
}
