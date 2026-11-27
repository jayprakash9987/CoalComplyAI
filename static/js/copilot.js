(function(){
  function formatMarkdownLite(text){
    if(!text) return "";
    let t=text.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
    t=t.replace(/^### (.+)$/gm,"<h3>$1</h3>");
    t=t.replace(/\*\*(.+?)\*\*/g,"<strong>$1</strong>");
    t=t.replace(/\*(.+?)\*/g,"<em>$1</em>");
    t=t.replace(/`([^`]+)`/g,"<code>$1</code>");
    const lines=t.split("\n"),parts=[];let inUl=false,inOl=false;
    const closeLists=()=>{if(inUl){parts.push("</ul>");inUl=false}if(inOl){parts.push("</ol>");inOl=false}};
    for(const raw of lines){
      const line=raw.trim();if(!line){closeLists();continue}
      if(line.startsWith("<h3>")){closeLists();parts.push(line)}
      else if(/^[-*]\s+/.test(line)){if(inOl){parts.push("</ol>");inOl=false}if(!inUl){parts.push("<ul>");inUl=true}parts.push(`<li>${line.replace(/^[-*]\s+/,"")}</li>`)}
      else if(/^\d+\.\s+/.test(line)){if(inUl){parts.push("</ul>");inUl=false}if(!inOl){parts.push("<ol>");inOl=true}parts.push(`<li>${line.replace(/^\d+\.\s+/,"")}</li>`)}
      else{closeLists();parts.push(`<p>${line}</p>`)}
    }
    closeLists();return parts.join("");
  }
  window.MineCopilotHelper={formatMarkdownLite};
  window.copilotState=function(initialMessages=[]){
    return{
      drawerOpen:false,messages:initialMessages,input:"",loading:false,
      quickPrompts:["Summarize today's critical breaches","Generate safety shift briefing","Check ventilation compliance","Draft a DGMS incident report for Jharia Sector 4"],
      async init(){
        if(!this.messages||this.messages.length===0) await this.loadHistory();
        window.addEventListener("open-minecopilot",()=>{this.drawerOpen=true;this.$nextTick(()=>this.scrollToBottom())});
      },
      async loadHistory(){
        try{const res=await fetch("/api/copilot/history/");if(window.MineAuth&&await window.MineAuth.handleUnauthenticatedResponse(res)) return;if(res.ok){const d=await res.json();this.messages=d.messages||[];this.$nextTick(()=>this.scrollToBottom())}}catch(e){console.error(e)}
      },
      async sendPrompt(textOverride=null){
        const msg=(textOverride!==null?textOverride:this.input).trim();
        if(!msg||this.loading) return;
        if(textOverride===null) this.input="";
        this.messages.push({id:Date.now(),role:"user",content:msg,created_at_formatted:"Now"});
        this.loading=true;this.$nextTick(()=>this.scrollToBottom());
        try{
          const csrf=window.MineAnimations?window.MineAnimations.getCsrfToken():"";
          const res=await fetch("/api/copilot/chat/",{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({message:msg})});
          if(window.MineAuth&&await window.MineAuth.handleUnauthenticatedResponse(res)) return;
          if(!res.ok) throw new Error(`HTTP ${res.status}`);
          const data=await res.json();if(data.assistant_message) this.messages.push(data.assistant_message);
        }catch(e){this.messages.push({id:Date.now()+1,role:"assistant",content:"Unable to reach MineCopilot API. Verify the Django server is running.",provider_used:"error",created_at_formatted:"Now"})}
        finally{this.loading=false;this.$nextTick(()=>this.scrollToBottom())}
      },
      async clearHistory(){
        const csrf=window.MineAnimations?window.MineAnimations.getCsrfToken():"";
        const res=await fetch("/api/copilot/clear/",{method:"POST",headers:{"X-CSRFToken":csrf}});
        if(window.MineAuth&&await window.MineAuth.handleUnauthenticatedResponse(res)) return;
        if(res.ok) this.messages=[];
      },
      renderContent(content){return formatMarkdownLite(content)},
      scrollToBottom(){document.querySelectorAll("[data-copilot-scroll]").forEach(el=>{el.scrollTop=el.scrollHeight})},
    };
  };
})();
