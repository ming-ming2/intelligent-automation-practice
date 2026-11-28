// Deliberately limited Markdown subset. Never emits HTML or loads remote images.
export function safeLink(value) {
  try { const u = new URL(value); return ['http:', 'https:'].includes(u.protocol) ? u.href : null } catch { return null }
}
export function inlineTokens(value) {
  const text=String(value ?? ''), tokens=[]
  const re=/`([^`\n]+)`|!?\[([^\]\n]*)\]\(([^\s)]+)\)|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*/g
  let pos=0
  for(const m of text.matchAll(re)) {
    if(m.index>pos) tokens.push({type:'text',text:text.slice(pos,m.index)})
    if(m[1]!==undefined) tokens.push({type:'code',text:m[1]})
    else if(m[2]!==undefined) {const url=safeLink(m[3]);tokens.push(url?{type:'link',text:(m[0].startsWith('!')?'이미지: ':'')+(m[2]||'원문'),url}:{type:'text',text:m[0]})}
    else tokens.push({type:m[4]!==undefined?'strong':'em',text:m[4]??m[5]})
    pos=m.index+m[0].length
  }
  if(pos<text.length) tokens.push({type:'text',text:text.slice(pos)})
  return tokens
}
export function blocks(value) {
  const lines=String(value??'').replace(/\r\n?/g,'\n').split('\n'), out=[]
  let i=0
  const list=/^\s*(?:(\d+)\.\s+|[-*+]\s+)(.*)$/
  const fence=/^\s*(`{3,}|~{3,})\s*([\w+-]*)\s*$/
  const special=s=>!s.trim()||fence.test(s)||/^#{1,6}\s+/.test(s)||list.test(s)||/^>\s?/.test(s)
  while(i<lines.length) {
    const line=lines[i]; if(!line.trim()){i++;continue}
    let m=line.match(fence)
    if(m){const marker=m[1][0],len=m[1].length, body=[];i++;while(i<lines.length){const t=lines[i].trim();if(t.length>=len&&[...t].every(c=>c===marker)){i++;break}body.push(lines[i++])}out.push({type:'code',lang:m[2],text:body.join('\n')});continue}
    m=line.match(/^(#{1,6})\s+(.*)$/);if(m){out.push({type:'heading',level:Math.min(4,m[1].length+1),text:m[2]});i++;continue}
    m=line.match(list);if(m){const ordered=!!m[1],start=ordered?Number(m[1]):1,items=[];while(i<lines.length){const x=lines[i].match(list);if(!x||!!x[1]!==ordered)break;items.push(x[2]);i++}out.push({type:'list',ordered,start,items});continue}
    if(/^>\s?/.test(line)){const q=[];while(i<lines.length&&/^>\s?/.test(lines[i]))q.push(lines[i++].replace(/^>\s?/,''));out.push({type:'quote',text:q.join('\n')});continue}
    // HTML stays visible as plain text, including img tags. No automatic network requests.
    const p=[line];i++;while(i<lines.length&&!special(lines[i]))p.push(lines[i++]);out.push({type:'paragraph',text:p.join('\n')})
  }
  return out
}
export function codeTokens(text,lang) {
  if(!/^(py|python)$/i.test(lang||''))return [{type:'plain',text}]
  const re=/(#[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b(?:import|from|as|def|class|if|elif|else|for|while|return|with|in|not|and|or|is|try|except|finally|raise|pass|None|True|False)\b)/g
  let pos=0;const tokens=[]
  for(const m of text.matchAll(re)){if(m.index>pos)tokens.push({type:'plain',text:text.slice(pos,m.index)});tokens.push({type:m[0][0]==='#'?'comment':/^['"]/.test(m[0])?'string':'keyword',text:m[0]});pos=m.index+m[0].length}
  if(pos<text.length)tokens.push({type:'plain',text:text.slice(pos)});return tokens
}
