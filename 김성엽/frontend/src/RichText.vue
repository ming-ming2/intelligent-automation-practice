<script>
import { defineComponent, h, ref } from 'vue'
import { blocks, inlineTokens, codeTokens } from './markdown.js'
export default defineComponent({
  props:{text:{type:String,default:''}},
  setup(props){
    const copied=ref(-1),failed=ref(-1)
    async function copy(code,i){try{await navigator.clipboard.writeText(code);copied.value=i;failed.value=-1}catch{failed.value=i;copied.value=-1}}
    function inline(text){return inlineTokens(text).map(t=>t.type==='text'?t.text:t.type==='link'?h('a',{href:t.url,target:'_blank',rel:'noopener noreferrer'},t.text):h(t.type,{},t.text))}
    return ()=>h('div',{class:'rich-text'},blocks(props.text).map((b,i)=>{
      if(b.type==='code')return h('div',{class:'code-card',key:i},[h('div',{class:'code-toolbar'},[h('span',{},b.lang||'코드'),h('button',{type:'button',class:'copy-code',onClick:()=>copy(b.text,i)},copied.value===i?'복사 완료':failed.value===i?'복사 실패 · 직접 선택':'코드 복사')]),h('pre',{},[h('code',{},codeTokens(b.text,b.lang).map(t=>h('span',{class:`syntax-${t.type}`},t.text)))])])
      if(b.type==='list')return h(b.ordered?'ol':'ul',b.ordered?{start:b.start,key:i}:{key:i},b.items.map(t=>h('li',{},inline(t))))
      return h(b.type==='heading'?`h${b.level}`:b.type==='quote'?'blockquote':'p',{key:i},inline(b.text))
    }))
  }
})
</script>
