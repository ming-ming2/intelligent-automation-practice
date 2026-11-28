export async function api(path, body) {
  const res = await fetch(`/api${path}`, body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)})
  const value = await res.json().catch(()=>({detail:'API 응답을 읽을 수 없습니다.'}))
  if (!res.ok) throw new Error(typeof value.detail === 'string' ? value.detail : JSON.stringify(value.detail || value))
  return value
}
