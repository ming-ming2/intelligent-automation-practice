import test from 'node:test'
import assert from 'node:assert/strict'
import {blocks, inlineTokens, codeTokens, safeLink} from '../src/markdown.js'
test('heading, lists, fenced code, and source indentation',()=>{
 const a=blocks('### Summary\n\n- 첫째\n- 둘째\n\n2. 다음\n3. 마지막\n\n```Python\nif True:\n    print("안녕")\n```')
 assert.deepEqual(a.map(x=>x.type),['heading','list','list','code'])
 assert.equal(a[2].start,2);assert.equal(a[3].text,'if True:\n    print("안녕")');assert.equal(a[3].lang,'Python')
})
test('only absolute HTTP(S) links, no unsafe scheme',()=>{
 for(const v of ['javascript:alert(1)','data:text/html,hi','file:///etc/passwd','//example.com'])assert.equal(safeLink(v),null)
 assert.equal(safeLink('https://github.com/streamlit/streamlit/issues/9667'),'https://github.com/streamlit/streamlit/issues/9667')
 assert.ok(inlineTokens('[unsafe](javascript:alert(1))').every(t=>t.type!=='link'))
})
test('HTML treated as literal text and markdown images as links',()=>{
 const html='<img src=x onerror=alert(1)> <script>alert(2)</script>'
 assert.equal(blocks(html)[0].text,html);assert.deepEqual(inlineTokens(html),[{type:'text',text:html}])
 const img=inlineTokens('![figure](https://example.com/a.png)')[0];assert.equal(img.type,'link');assert.equal(img.text,'이미지: figure')
})
test('inline code and emphasis retain literal contents',()=>{
 assert.deepEqual(inlineTokens('**원인**: `st.text_input`').map(t=>t.type),['strong','text','code'])
})
test('highlighting preserves original Python text',()=>{
 const s='import streamlit as st\n# comment\nif True:\n    st.write("한글")'
 const t=codeTokens(s,'Python');assert.equal(t.map(x=>x.text).join(''),s);assert.ok(t.some(x=>x.type==='keyword'));assert.ok(t.some(x=>x.type==='comment'))
})
test('unclosed fences and empty content are handled',()=>{assert.deepEqual(blocks(''),[]);assert.equal(blocks('```py\nprint(1)')[0].text,'print(1)')})
