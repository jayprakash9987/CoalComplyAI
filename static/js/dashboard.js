(function(){
  window.dashboardApp=function(initialData){return{
    kpis:initialData.kpis||{},mines:initialData.mines||[],sectors:initialData.sectors||[],alerts:initialData.alerts||[],
    selectedSector:null,telemetrySectorFilter:"all",viewMode:"Tactical",autoRotate:true,twin:null,
    charts:{gas:null,pm:null,trend:null},modalOpen:false,modalAlert:null,modalAction:"RESOLVE",
    modalOperator:"A. K. Verma (Shift Safety Officer)",modalNotes:"",submittingAction:false,toastMessage:"",
    async init(){this.$nextTick(()=>{this.init3DTwin();this.fetchAndRenderCharts()})},
    init3DTwin(){
      const viewport=document.getElementById("mine-3d-viewport");
      if(!viewport||typeof window.MineDigitalTwin==="undefined"||typeof THREE==="undefined") return;
      this.twin=new window.MineDigitalTwin(viewport,this.sectors,{onSelectSector:(s)=>{this.selectedSector=s}});
      const critical=this.sectors.find(s=>s.risk_level==="CRITICAL")||this.sectors[0];
      if(critical){this.selectedSector=critical;this.twin.selectedSectorId=critical.id}
    },
    setViewMode(mode){this.viewMode=mode;if(this.twin) this.twin.setViewMode(mode)},
    toggleAutoRotate(){this.autoRotate=!this.autoRotate;if(this.twin) this.twin.setAutoRotate(this.autoRotate)},
    resetCamera(){if(this.twin) this.twin.resetCamera()},
    focusSector(sec){this.selectedSector=sec;if(this.twin) this.twin.selectSectorById(sec.id)},
    async filterTelemetryBySector(id){this.telemetrySectorFilter=id;await this.fetchAndRenderCharts()},
    async fetchAndRenderCharts(){
      try{
        const q=this.telemetrySectorFilter&&this.telemetrySectorFilter!=="all"?`?sector_id=${this.telemetrySectorFilter}`:"";
        const res=await fetch(`/api/telemetry/${q}`);if(window.MineAuth&&await window.MineAuth.handleUnauthenticatedResponse(res)) return;if(!res.ok) return;
        const d=await res.json();this.renderGasChart(d);this.renderPmChart(d);this.renderTrendChart(d.compliance_trends||[]);
      }catch(e){console.error("Chart error:",e)}
    },
    renderGasChart(d){
      const canvas=document.getElementById("chart-gas-telemetry");if(!canvas||typeof Chart==="undefined") return;
      const ctx=canvas.getContext("2d");
      const ch4g=ctx.createLinearGradient(0,0,0,220);ch4g.addColorStop(0,"rgba(239,68,68,0.42)");ch4g.addColorStop(1,"rgba(239,68,68,0.0)");
      const cog=ctx.createLinearGradient(0,0,0,220);cog.addColorStop(0,"rgba(56,189,248,0.35)");cog.addColorStop(1,"rgba(56,189,248,0.0)");
      if(this.charts.gas) this.charts.gas.destroy();
      this.charts.gas=new Chart(ctx,{type:"line",data:{labels:d.labels||[],datasets:[
        {label:"CH₄ (% vol)",data:d.methane_ch4||[],borderColor:"#ef4444",backgroundColor:ch4g,borderWidth:2.2,pointRadius:2.5,fill:true,tension:0.36,yAxisID:"y"},
        {label:"CO (ppm)",data:d.carbon_monoxide_co||[],borderColor:"#38bdf8",backgroundColor:cog,borderWidth:2.2,pointRadius:2.5,fill:true,tension:0.36,yAxisID:"y1"}
      ]},options:{responsive:true,maintainAspectRatio:false,interaction:{mode:"index",intersect:false},
        plugins:{legend:{labels:{color:"#cbd5e1",font:{size:11}}}},
        scales:{x:{ticks:{color:"#64748b",font:{size:10}},grid:{color:"rgba(148,163,184,0.08)"}},
          y:{type:"linear",position:"left",ticks:{color:"#fca5a5",font:{size:10}},grid:{color:"rgba(148,163,184,0.08)"},title:{display:true,text:"CH₄ %",color:"#f87171",font:{size:10}}},
          y1:{type:"linear",position:"right",ticks:{color:"#7dd3fc",font:{size:10}},grid:{drawOnChartArea:false},title:{display:true,text:"CO ppm",color:"#38bdf8",font:{size:10}}}}}});
    },
    renderPmChart(d){
      const canvas=document.getElementById("chart-pm-telemetry");if(!canvas||typeof Chart==="undefined") return;
      const ctx=canvas.getContext("2d");
      const p25g=ctx.createLinearGradient(0,0,0,220);p25g.addColorStop(0,"rgba(16,185,129,0.38)");p25g.addColorStop(1,"rgba(16,185,129,0.0)");
      const p10g=ctx.createLinearGradient(0,0,0,220);p10g.addColorStop(0,"rgba(245,158,11,0.34)");p10g.addColorStop(1,"rgba(245,158,11,0.0)");
      if(this.charts.pm) this.charts.pm.destroy();
      this.charts.pm=new Chart(ctx,{type:"line",data:{labels:d.labels||[],datasets:[
        {label:"PM2.5 (µg/m³)",data:d.pm25||[],borderColor:"#10b981",backgroundColor:p25g,borderWidth:2.2,pointRadius:2,fill:true,tension:0.35},
        {label:"PM10 (µg/m³)",data:d.pm10||[],borderColor:"#f59e0b",backgroundColor:p10g,borderWidth:2.2,pointRadius:2,fill:true,tension:0.35}
      ]},options:{responsive:true,maintainAspectRatio:false,interaction:{mode:"index",intersect:false},
        plugins:{legend:{labels:{color:"#cbd5e1",font:{size:11}}}},
        scales:{x:{ticks:{color:"#64748b",font:{size:10}},grid:{color:"rgba(148,163,184,0.08)"}},
          y:{ticks:{color:"#94a3b8",font:{size:10}},grid:{color:"rgba(148,163,184,0.08)"}}}}});
    },
    renderTrendChart(trends){
      const canvas=document.getElementById("chart-compliance-trend");if(!canvas||typeof Chart==="undefined") return;
      const ctx=canvas.getContext("2d");
      if(this.charts.trend) this.charts.trend.destroy();
      this.charts.trend=new Chart(ctx,{type:"line",data:{labels:trends.map(t=>t.month_label),datasets:[
        {label:"Korba Gevra",data:trends.map(t=>t.korba_score),borderColor:"#10b981",backgroundColor:"rgba(16,185,129,0.12)",borderWidth:2.2,tension:0.35,fill:true},
        {label:"Singrauli Jayant",data:trends.map(t=>t.singrauli_score),borderColor:"#38bdf8",borderWidth:2.2,tension:0.35},
        {label:"Jharia Block-IV",data:trends.map(t=>t.jharia_score),borderColor:"#f59e0b",borderWidth:2.2,tension:0.35},
        {label:"DGMS Benchmark",data:trends.map(t=>t.national_benchmark),borderColor:"#64748b",borderDash:[5,5],borderWidth:1.5,pointRadius:0}
      ]},options:{responsive:true,maintainAspectRatio:false,interaction:{mode:"index",intersect:false},
        plugins:{legend:{labels:{color:"#cbd5e1",font:{size:11}}}},
        scales:{x:{ticks:{color:"#64748b",font:{size:10}},grid:{color:"rgba(148,163,184,0.08)"}},
          y:{min:60,max:100,ticks:{color:"#94a3b8",font:{size:10}},grid:{color:"rgba(148,163,184,0.08)"}}}}});
    },
    openAlertModal(alert,actionType){
      this.modalAlert=alert;this.modalAction=actionType;
      this.modalNotes=actionType==="RESOLVE"?"Auxiliary ventilation boosted & CH₄/CO verified below CMR 2017 limits.":"Shift Overman dispatched for immediate gas & ventilation verification.";
      this.modalOpen=true;
    },
    async submitAlertAction(){
      if(!this.modalAlert||this.submittingAction) return;this.submittingAction=true;
      try{
        const csrf=window.MineAnimations?window.MineAnimations.getCsrfToken():"";
        const res=await fetch(`/api/alerts/${this.modalAlert.id}/action/`,{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({action:this.modalAction,acknowledged_by:this.modalOperator,resolution_notes:this.modalNotes})});
        if(window.MineAuth&&await window.MineAuth.handleUnauthenticatedResponse(res)) return;
        if(!res.ok) throw new Error("Failed");
        const data=await res.json();
        const idx=this.alerts.findIndex(a=>a.id===data.alert.id);if(idx!==-1) this.alerts.splice(idx,1,data.alert);
        if(data.sector){const si=this.sectors.findIndex(s=>s.id===data.sector.id);if(si!==-1) this.sectors.splice(si,1,data.sector);if(this.selectedSector&&this.selectedSector.id===data.sector.id) this.selectedSector=data.sector;if(this.twin) this.twin.updateSectors(this.sectors)}
        if(data.kpis) this.updateKpisAnimated(data.kpis);
        this.modalOpen=false;this.showToast(`${data.alert.alert_code} marked as ${data.alert.status}.`);
      }catch(e){console.error(e);this.showToast("Error updating alert.")}
      finally{this.submittingAction=false}
    },
    async simulateSpikeFromDashboard(){
      try{
        const csrf=window.MineAnimations?window.MineAnimations.getCsrfToken():"";
        const res=await fetch("/api/simulate-spike/",{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({})});
        if(window.MineAuth&&await window.MineAuth.handleUnauthenticatedResponse(res)) return;
        if(!res.ok) return;const data=await res.json();
        if(data.alert) this.alerts.unshift(data.alert);
        if(data.sector){const si=this.sectors.findIndex(s=>s.id===data.sector.id);if(si!==-1) this.sectors.splice(si,1,data.sector);this.selectedSector=data.sector;if(this.twin){this.twin.updateSectors(this.sectors);this.twin.selectedSectorId=data.sector.id}}
        if(data.kpis) this.updateKpisAnimated(data.kpis);
        await this.fetchAndRenderCharts();this.showToast(`Spike at ${data.sector.sector_code}: CH₄ ${data.sector.methane_ch4}%!`);
      }catch(e){console.error(e)}
    },
    updateKpisAnimated(kpis){
      this.kpis=kpis;
      if(window.MineAnimations){
        window.MineAnimations.animateCountUp(document.getElementById("kpi-compliance"),kpis.overall_compliance,1,"%");
        window.MineAnimations.animateCountUp(document.getElementById("kpi-active-mines"),kpis.active_mines,0,"");
        window.MineAnimations.animateCountUp(document.getElementById("kpi-critical-alerts"),kpis.critical_alerts,0,"");
        window.MineAnimations.animateCountUp(document.getElementById("kpi-pending-audits"),kpis.pending_audits,0,"");
      }
    },
    showToast(msg){this.toastMessage=msg;setTimeout(()=>{if(this.toastMessage===msg) this.toastMessage=""},4000)},
    badgeClasses(sev){return sev==="CRITICAL"?"border-rose-500/40 bg-rose-500/15 text-rose-300":sev==="WARNING"?"border-amber-500/40 bg-amber-500/15 text-amber-300":"border-emerald-500/40 bg-emerald-500/15 text-emerald-300"},
    statusClasses(st){return st==="RESOLVED"?"border-emerald-500/40 bg-emerald-500/15 text-emerald-300":st==="ACKNOWLEDGED"?"border-sky-500/40 bg-sky-500/15 text-sky-300":"border-rose-500/40 bg-rose-500/15 text-rose-300"},
  }};
})();
