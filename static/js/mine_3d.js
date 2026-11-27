(function(){
  const STATUS_COLORS={COMPLIANT:0x10b981,WARNING:0xf59e0b,CRITICAL:0xef4444};
  class MineDigitalTwin{
    constructor(containerEl,sectors,options={}){
      this.container=containerEl;this.sectors=sectors||[];this.onSelectSector=options.onSelectSector||function(){};
      this.viewMode="Tactical";this.autoRotate=true;this.selectedSectorId=null;
      this.beacons=new Map();this.pitMeshes=[];this.pitEdges=[];this.raycaster=new THREE.Raycaster();
      this.pointer=new THREE.Vector2();this.clock=new THREE.Clock();this.animFrameId=null;
      this.prefersReducedMotion=window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      this.beaconTargets=[];
      this._initScene();this._buildTerrainAndPit();this._buildUndergroundTunnels();this._buildBeacons();
      this._bindEvents();this.setViewMode(this.viewMode);this._animate();
    }
    _initScene(){
      const w=Math.max(this.container.clientWidth,320),h=Math.max(this.container.clientHeight,340);
      this.scene=new THREE.Scene();this.scene.fog=new THREE.FogExp2(0x070b14,0.022);
      this.camera=new THREE.PerspectiveCamera(44,w/h,0.1,180);this.camera.position.set(13.5,11.5,16.5);
      this.renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,powerPreference:"high-performance"});
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));this.renderer.setSize(w,h);
      this.renderer.setClearColor(0x070b14,0);this.container.innerHTML="";this.container.appendChild(this.renderer.domElement);
      this.controls=new THREE.OrbitControls(this.camera,this.renderer.domElement);
      this.controls.enableDamping=true;this.controls.dampingFactor=0.06;
      this.controls.maxPolarAngle=Math.PI*0.62;this.controls.minDistance=7;this.controls.maxDistance=32;
      this.controls.autoRotate=!this.prefersReducedMotion&&this.autoRotate;this.controls.autoRotateSpeed=0.55;
      this.controls.target.set(0,0.2,0);
      const ambient=new THREE.AmbientLight(0x94a3b8,0.75);this.scene.add(ambient);
      const key=new THREE.DirectionalLight(0x38bdf8,1.3);key.position.set(12,20,10);this.scene.add(key);
      const rim=new THREE.DirectionalLight(0x10b981,0.85);rim.position.set(-14,9,-12);this.scene.add(rim);
    }
    _buildTerrainAndPit(){
      const grid=new THREE.GridHelper(32,32,0x1e3a5f,0x0f1e36);grid.position.y=-3.4;
      grid.material.transparent=true;grid.material.opacity=0.55;this.scene.add(grid);
      for(let i=0;i<6;i++){
        const geo=new THREE.CylinderGeometry(9.2-i*1.15,8.4-i*1.15,0.58,28,1,true);
        geo.scale(1.18,1.0,0.88);
        const mat=new THREE.MeshStandardMaterial({color:new THREE.Color().setHSL(0.58,0.35,0.11+(6-i)*0.018),roughness:0.75,metalness:0.25,side:THREE.DoubleSide,transparent:true,opacity:0.82});
        const mesh=new THREE.Mesh(geo,mat);mesh.position.y=2.75-i*0.56;this.scene.add(mesh);this.pitMeshes.push({mesh,index:i});
        const edgeGeo=new THREE.EdgesGeometry(geo,22);
        const edgeMat=new THREE.LineBasicMaterial({color:0x38bdf8,transparent:true,opacity:0.28+(6-i)*0.04});
        const edgeLine=new THREE.LineSegments(edgeGeo,edgeMat);edgeLine.position.copy(mesh.position);this.scene.add(edgeLine);this.pitEdges.push(edgeLine);
      }
      const floorGeo=new THREE.CircleGeometry(2.6,28);floorGeo.rotateX(-Math.PI/2);floorGeo.scale(1.18,1,0.88);
      const floor=new THREE.Mesh(floorGeo,new THREE.MeshStandardMaterial({color:0x0b1628,roughness:0.9,metalness:0.1,transparent:true,opacity:0.85}));
      floor.position.y=-0.3;this.scene.add(floor);this.pitMeshes.push({mesh:floor,index:6});
    }
    _buildUndergroundTunnels(){
      const paths=[
        [new THREE.Vector3(-7.5,-1.2,2.6),new THREE.Vector3(-2.5,-2.4,2.6),new THREE.Vector3(3.5,-2.4,2.0)],
        [new THREE.Vector3(-2.6,1.5,-3.4),new THREE.Vector3(-2.6,-2.4,-3.4),new THREE.Vector3(5.4,-2.2,-3.2)],
        [new THREE.Vector3(-5.2,-2.4,2.6),new THREE.Vector3(-2.6,-2.4,-3.4)],
        [new THREE.Vector3(5.4,-2.2,-3.2),new THREE.Vector3(3.0,2.3,-5.1)],
      ];
      const tg=new THREE.Group();
      paths.forEach(pts=>{
        const curve=new THREE.CatmullRomCurve3(pts);
        const tube=new THREE.Mesh(new THREE.TubeGeometry(curve,24,0.18,8,false),new THREE.MeshBasicMaterial({color:0x0ea5e9,wireframe:true,transparent:true,opacity:0.36}));
        tg.add(tube);
        const lineGeo=new THREE.BufferGeometry().setFromPoints(curve.getPoints(32));
        tg.add(new THREE.Line(lineGeo,new THREE.LineBasicMaterial({color:0x38bdf8,transparent:true,opacity:0.72})));
      });
      this.scene.add(tg);
      const pCount=110,pos=new Float32Array(pCount*3);
      for(let i=0;i<pCount;i++){pos[i*3]=(Math.random()-0.5)*16;pos[i*3+1]=(Math.random()-0.4)*6;pos[i*3+2]=(Math.random()-0.5)*12}
      const pGeo=new THREE.BufferGeometry();pGeo.setAttribute("position",new THREE.BufferAttribute(pos,3));
      this.airflowParticles=new THREE.Points(pGeo,new THREE.PointsMaterial({color:0x38bdf8,size:0.085,transparent:true,opacity:0.55}));
      this.scene.add(this.airflowParticles);
    }
    _buildBeacons(){
      this.sectors.forEach(sec=>{
        const group=new THREE.Group();group.position.set(sec.coord_x,sec.coord_y,sec.coord_z);
        const color=STATUS_COLORS[sec.risk_level]||STATUS_COLORS.COMPLIANT;
        const beam=new THREE.Mesh(new THREE.CylinderGeometry(0.035,0.035,1.9,8),new THREE.MeshBasicMaterial({color,transparent:true,opacity:0.55}));
        beam.position.y=0.95;group.add(beam);
        const core=new THREE.Mesh(new THREE.OctahedronGeometry(0.32,0),new THREE.MeshStandardMaterial({color,emissive:color,emissiveIntensity:0.95,roughness:0.2,metalness:0.6}));
        core.position.y=0.35;core.userData={sectorId:sec.id};group.add(core);
        const hit=new THREE.Mesh(new THREE.SphereGeometry(0.75,12,12),new THREE.MeshBasicMaterial({visible:false}));
        hit.position.y=0.45;hit.userData={sectorId:sec.id};group.add(hit);this.beaconTargets.push(hit);
        const ringGeo=new THREE.RingGeometry(0.42,0.52,28);ringGeo.rotateX(-Math.PI/2);
        const ring=new THREE.Mesh(ringGeo,new THREE.MeshBasicMaterial({color,side:THREE.DoubleSide,transparent:true,opacity:0.85}));
        ring.position.y=0.06;group.add(ring);
        const pGeo=new THREE.RingGeometry(0.45,0.58,32);pGeo.rotateX(-Math.PI/2);
        const pulseRing=new THREE.Mesh(pGeo,new THREE.MeshBasicMaterial({color,side:THREE.DoubleSide,transparent:true,opacity:0.0}));
        pulseRing.position.y=0.05;group.add(pulseRing);
        this.scene.add(group);
        this.beacons.set(sec.id,{group,core,ring,pulseRing,beam,data:sec});
      });
    }
    updateSectors(updated){
      this.sectors=updated||[];
      this.sectors.forEach(sec=>{
        const entry=this.beacons.get(sec.id);if(!entry) return;
        entry.data=sec;const hex=STATUS_COLORS[sec.risk_level]||STATUS_COLORS.COMPLIANT;
        entry.core.material.color.setHex(hex);entry.core.material.emissive.setHex(hex);
        entry.ring.material.color.setHex(hex);entry.pulseRing.material.color.setHex(hex);entry.beam.material.color.setHex(hex);
      });
    }
    selectSectorById(sectorId){
      this.selectedSectorId=sectorId;
      const entry=this.beacons.get(sectorId);
      if(entry) this.onSelectSector(entry.data);
    }
    setViewMode(mode){
      this.viewMode=mode;
      this.pitMeshes.forEach(({mesh,index})=>{
        if(mode==="Wireframe"){mesh.material.wireframe=true;mesh.material.opacity=0.25;mesh.material.color.setHex(0x0ea5e9)}
        else if(mode==="Thermal"){mesh.material.wireframe=false;mesh.material.opacity=0.88;mesh.material.color.setHex(index>=4?0x7f1d1d:index>=2?0x1e3a5f:0x0f2942)}
        else{mesh.material.wireframe=false;mesh.material.opacity=0.82;mesh.material.color.setHSL(0.58,0.35,0.11+(6-Math.min(index,5))*0.018)}
      });
      this.pitEdges.forEach(e=>{
        if(mode==="Thermal"){e.material.color.setHex(0xf59e0b);e.material.opacity=0.42}
        else{e.material.color.setHex(0x38bdf8);e.material.opacity=mode==="Wireframe"?0.65:0.35}
      });
    }
    setAutoRotate(enabled){this.autoRotate=Boolean(enabled);this.controls.autoRotate=!this.prefersReducedMotion&&this.autoRotate}
    resetCamera(){this.camera.position.set(13.5,11.5,16.5);this.controls.target.set(0,0.2,0);this.controls.update()}
    _bindEvents(){
      const dom=this.renderer.domElement;
      dom.addEventListener("pointerdown",e=>{this._pointerDownPos={x:e.clientX,y:e.clientY}});
      dom.addEventListener("pointerup",e=>{
        if(!this._pointerDownPos) return;
        if(Math.hypot(e.clientX-this._pointerDownPos.x,e.clientY-this._pointerDownPos.y)>6) return;
        const rect=dom.getBoundingClientRect();
        this.pointer.x=((e.clientX-rect.left)/rect.width)*2-1;
        this.pointer.y=-((e.clientY-rect.top)/rect.height)*2+1;
        this.raycaster.setFromCamera(this.pointer,this.camera);
        const hits=this.raycaster.intersectObjects(this.beaconTargets,false);
        if(hits.length>0) this.selectSectorById(hits[0].object.userData.sectorId);
      });
      dom.addEventListener("pointermove",e=>{
        const rect=dom.getBoundingClientRect();
        this.pointer.x=((e.clientX-rect.left)/rect.width)*2-1;
        this.pointer.y=-((e.clientY-rect.top)/rect.height)*2+1;
        this.raycaster.setFromCamera(this.pointer,this.camera);
        dom.style.cursor=this.raycaster.intersectObjects(this.beaconTargets,false).length>0?"pointer":"grab";
      });
      this._resizeHandler=()=>{
        const w=Math.max(this.container.clientWidth,300),h=Math.max(this.container.clientHeight,320);
        this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.renderer.setSize(w,h);
      };
      window.addEventListener("resize",this._resizeHandler);
      if(typeof ResizeObserver!=="undefined"){this._ro=new ResizeObserver(()=>this._resizeHandler());this._ro.observe(this.container)}
    }
    _animate(){
      this.animFrameId=requestAnimationFrame(()=>this._animate());
      const elapsed=this.clock.getElapsedTime();
      this.beacons.forEach((entry,sectorId)=>{
        const isCritical=entry.data.risk_level==="CRITICAL",isSelected=sectorId===this.selectedSectorId;
        if(!this.prefersReducedMotion){entry.core.rotation.y=elapsed*(isCritical?2.2:1.0);entry.core.position.y=0.35+Math.sin(elapsed*2.4+sectorId)*0.08}
        entry.core.scale.setScalar(isSelected?1.32:1.0);
        if(isCritical&&!this.prefersReducedMotion){
          const phase=(elapsed*1.15+sectorId*0.25)%1,s=1.0+phase*3.1;
          entry.pulseRing.scale.set(s,s,s);entry.pulseRing.material.opacity=(1-phase)*0.85;
        }else if(isSelected){entry.pulseRing.scale.set(1.75,1.75,1.75);entry.pulseRing.material.opacity=0.48}
        else{entry.pulseRing.material.opacity=0.0}
      });
      if(this.airflowParticles&&!this.prefersReducedMotion) this.airflowParticles.rotation.y=elapsed*0.035;
      this.controls.update();this.renderer.render(this.scene,this.camera);
    }
  }
  window.MineDigitalTwin=MineDigitalTwin;
})();
