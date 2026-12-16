import io
p='web/index.src.html'; s=io.open(p,encoding='utf-8').read()

# 1) 휴식 상태 라벨
s=s.replace("""      meeting:'회의 중',idle:'멍때리는 중',chat:'대화 중'}[this.state]||'일하는 중';""",
"""      meeting:'회의 중',idle:'멍때리는 중',chat:'대화 중',
      sofa:'소파에 누워 쉬는 중',sleep:'자는 중'}[this.state]||'일하는 중';""")

# 2) 소파/수면 행동 + pose
s=s.replace("""  next(){
    const r=Math.random();
    if(r<0.38) this.goTo(this.home,'work');
    else if(r<0.58) this.goTo(coffeePoint(),'coffee');
    else if(r<0.72) this.goTo(meetingPoint(),'meeting');
    else if(r<0.92) this.goTo(randomWalkable(),'walk');
    else { this.state='idle'; this.timer=2+Math.random()*3; }""",
"""  next(){
    const r=Math.random();
    this.pose='stand';
    if(r<0.40){ this.goTo(this.home,'work'); this.pose='sit'; }
    else if(r<0.56){ this.goTo(coffeePoint(),'coffee'); }
    else if(r<0.66){ this.goTo(sofaPoint(),'sofa'); this.pose='lie'; }
    else if(r<0.74){ this.goTo(sofaPoint(),'sleep'); this.pose='sleep'; }
    else if(r<0.80){ this.goTo(meetingPoint(),'meeting'); }
    else if(r<0.94){ this.goTo(randomWalkable(),'walk'); }
    else { this.state='idle'; this.timer=2+Math.random()*3; }""")

s=s.replace("""      if(this.state==='work') this.typePhase+=dt*6;
      if(this.timer<=0 && this.state!=='chat') this.next();""",
"""      if(this.state==='work') this.typePhase+=dt*6;
      if(this.state==='sleep'){
        this.zzz=(this.zzz||0)-dt;
        if(this.zzz<=0){ this.zzz=6+Math.random()*6; this.say('💤',2.2); }
      }
      if(this.timer<=0 && this.state!=='chat') this.next();""")

# 3) 소파 지점 + pose 초기화
s=s.replace("""  goTo(tile,state){""","""  get lying(){ return (this.pose==='lie'||this.pose==='sleep') && this.path.length===0; }
  goTo(tile,state){""")
s=s.replace("""function coffeePoint(){""","""function sofaPoint(){
  for(const [x,y] of [[2,10],[3,10],[4,10],[2,9]]) if(walkable(x,y)) return [x,y];
  return randomWalkable();
}
function coffeePoint(){""")

# 4) 눕기 렌더 (캔버스 회전)
s=s.replace("""    draw(){
      for(const a of agents)""","""    draw(){
      for(const a of agents)""")
io.open(p,'w',encoding='utf-8').write(s)
print('web idle ok')
