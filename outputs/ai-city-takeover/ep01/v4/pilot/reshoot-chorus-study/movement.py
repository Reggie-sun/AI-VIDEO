"""Render the chorus blocking animatic. Run from any directory with ffmpeg available."""
from pathlib import Path
import math
import subprocess
import tempfile

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
MASTER = ROOT.parents[1] / "song/master/all-hands-r4-edc6c6bf.wav"
W, H, FPS = 1280, 720, 24
INK, DARK, PAPER = "#141a22", "#252d32", "#e9e0d0"
SILVER, HIGHLIGHT, ACCENT = "#c5c7c3", "#f8efdb", "#f24524"
sin, cos, pi = math.sin, math.cos, math.pi


def ramp(t, a, b):
    v = max(0., min(1., (t-a)/(b-a)))
    return v*v*(3-2*v)


def color(value):
    return tuple(int(value[i:i+2],16) for i in (5,3,1))


class Camera:
    def __init__(self, t, actor_x):
        if .18 <= t < 1.10:
            self.x, self.y, self.zoom = 850, 411-12*ramp(t,.18,1.10), 2.62
        elif t < 1.82:                 # Establish the counterflow and destination.
            self.x, self.y, self.zoom = 703-16*t, 386, .88+.035*t
        elif t < 4.59:               # Travel alongside, preserving the screen direction.
            self.x, self.y, self.zoom = actor_x+105, 460+3*cos(t*10), 1.43
        elif t < 6.88:               # Entire gesture and high rope within frame.
            self.x, self.y, self.zoom = 1056+13*ramp(t,4.59,6.88), 412, 1.57
        elif t < 9.63:               # Reveal the physical consequence.
            self.x, self.y, self.zoom = 730-16*ramp(t,6.88,9.63), 386, .92
        else:                        # Reaction in the foreground, guard behind.
            self.x, self.y, self.zoom = 897+15*ramp(t,9.63,14), 453, 1.22
        self.im = np.zeros((H,W,3),np.uint8)

    def points(self, pts):
        return np.asarray([((x-self.x)*self.zoom+W/2,(y-self.y)*self.zoom+H/2) for x,y in pts],dtype=np.int32)

    def poly(self, pts, fill, edge=None, thick=1):
        p=self.points(pts)
        cv2.fillPoly(self.im,[p],color(fill),cv2.LINE_AA)
        if edge: cv2.polylines(self.im,[p],True,color(edge),max(1,round(thick*self.zoom)),cv2.LINE_AA)

    def line(self, pts, fill, thick=1):
        cv2.polylines(self.im,[self.points(pts)],False,color(fill),max(1,round(thick*self.zoom)),cv2.LINE_AA)

    def oval(self,x,y,rx,ry,fill):
        q=self.points([(x,y)])[0]
        cv2.ellipse(self.im,q,(max(1,int(rx*self.zoom)),max(1,int(ry*self.zoom))),0,0,360,color(fill),-1,cv2.LINE_AA)


def actor_x(t):
    if t<1.1: return 532-51*t
    return 476+593*ramp(t,1.10,4.85)-31*ramp(t,5.55,7.17)-14*ramp(t,10.0,10.85)+3*sin(max(0,t-7.17)*2.5)*ramp(t,7.17,8.8)


def scene(c,t):
    c.im[:]=color("#77796f")
    c.poly([(-1000,-1000),(2500,-1000),(2500,468),(-1000,468)],"#bdc0ae")
    # Fluted masonry, warm practical light, high clerestory glazing.
    for x in range(-450,2200,87):
        c.poly([(x,60),(x+75,60),(x+55,393),(x-8,393)],"#d1cfb7")
        c.line([(x+4,62),(x-13,399)],"#a3a396",3)
        c.line([(x+63,75),(x+47,386)],"#c6beab",2)
    c.poly([(-700,306),(1900,263),(1900,487),(-700,507)],"#8e8f84")
    for x in range(-220,1900,115):
        c.poly([(x,334),(x+83,332),(x+75,457),(x-7,458)],"#bec0ac")
        c.poly([(x+8,345),(x+68,344),(x+62,450),(x+2,451)],"#3f494a")
        c.line([(x+8,430),(x+64,429)],"#adaf9e",3)
    # Tall, tensioned stage portal, side return left of the rope.
    c.poly([(469,60),(1111,60),(1111,472),(469,472)],"#222b2d")
    c.poly([(490,77),(1080,77),(1080,468),(490,468)],"#dfc09a")
    for x in range(508,1080,63):
        c.poly([(x,80),(x+15,80),(x+15,466),(x,466)],"#b5896c")
        c.line([(x+18,100),(x+19,431)],"#edd4a9",2)
    # The hanging textile itself: small offsets travel across its hem after release.
    fall=ramp(t,5.62,8.04)
    settle=sin(max(0,t-7.54)*7)*math.exp(-max(0,t-7.54)*2.6) if t>7.54 else 0
    def hem(x):
        return 109+346*fall+9*settle+5*sin(x*.045+t*2)*fall+3*cos(x*.021)
    c.poly([(478,65),(1099,65)]+[(x,hem(x)) for x in range(1099,477,-6)],"#632e33")
    for i,x in enumerate(range(478,1097,16)):
        c.poly([(x,65),(x+9,65),(x+12,hem(x+12)),(x,hem(x))],["#763b41","#563039","#834747"][i%3])
        c.line([(x+2,67),(x+4,hem(x+4)-3)],"#a2655f",1)
    c.line([(x,hem(x)) for x in range(478,1100,8)],"#c69377",4)
    for x in (463,1106):
        c.line([(x,52),(x,474)],"#252d30",7)
        c.line([(x+5,56),(x+5,469)],"#dfd2b6",2)
    c.line([(459,59),(1114,59)],"#333b39",8)
    for y in (50,65):
        c.line([(-380,y),(1670,y-19)],"#374240",4)
    for x in range(-200,1800,80):
        c.line([(x,66),(x+38,48),(x+78,65)],"#374240",3)
        if x%160==120:
            c.line([(x,66),(x-4,83)],DARK,4)
            c.poly([(x-13,82),(x+3,78),(x+11,96),(x-7,101)],DARK)
            c.line([(x-6,99),(x+9,95)],"#fff0bb",4)
    c.poly([(-1000,470),(2400,470),(2400,1100),(-1000,1100)],"#636967")
    c.poly([(-1000,519),(2400,492),(2400,689),(-1000,728)],"#d9c9aa")
    for y in (513,630,680):
        c.line([(-900,y+12),(1900,y-16)],"#9c9481",2)
    for x in (60,545,1020):
        c.poly([(x,517),(x+93,517),(x+275,695),(x+45,706)],"#c5b79c")
    for x in range(-450,2300,160):
        c.line([(x-120,718),(x+110,509)],"#b4a891",1)
    c.poly([(-490,716),(1930,677),(1930,703),(-490,744)],"#242d2e")
    c.line([(-440,715),(1900,680)],"#eee2c0",3)
    # Wing gap stays open to the right.
    c.line([(1154,127),(1154,473)],"#636a62",7)
    c.line([(1206,127),(1206,473)],"#636a62",7)


def figure(c,x,ground,scale,t,phase,direction,role,walk,reach=0,pull=0):
    main=role=="iris"
    tog=sin(phase)
    k=scale
    stride=walk*(35 if main else 23)
    lean=(15*walk if main else 4*walk)+reach*7+pull*11
    bob=(abs(cos(phase))*4*walk+sin(t*4.5)*1.25)
    settle=ramp(t,9.35,10.65) if main else 0
    hips_rise=9*settle
    hip=np.array([0.,-92+bob+pull*21-hips_rise])
    shoulder=np.array([lean+settle*4,-147+bob+pull*18-hips_rise+5*ramp(t,13.04,13.83)*settle])
    neck=shoulder+np.array([0,-7])
    head=neck+np.array([1,-15])
    def pt(p): return (x+direction*k*p[0],ground+k*p[1])
    def P(pts,fill,edge=None,th=1): c.poly([pt(p) for p in pts],fill,edge,th*k)
    def L(pts,fill,th=1): c.line([pt(p) for p in pts],fill,th*k)
    def O(p,rx,ry,fill):
        X,Y=pt(p);c.oval(X,Y,rx*k,ry*k,fill)
    def limb(a,b,r1,r2,fill,outline=None):
        a,b=np.array(a),np.array(b);v=b-a
        n=np.array([-v[1],v[0]])/max(1,np.linalg.norm(v))
        P([a+n*r1,b+n*r2,b-n*r2,a-n*r1],fill,outline)
    shade=("#4c5054" if main else "#303b40")
    boot="#262c32"
    coat=(SILVER if main else ("#525e61" if role=="slate" else "#9d7c65"))
    skin=("#c9ad96" if main else "#9d7969")
    O([1,2],25+stride*.28,3,"#9b9280")
    for side in (-1,1):
        swing=side*tog
        foot=np.array([side*7+stride*swing-(10 if not walk and side==-1 else 0), -max(0,side*cos(phase))*21*walk])
        if main and reach: foot[0]+=side*reach*13
        if main and side==-1: foot[1]-=11*sin(pi*ramp(t,9.95,10.79))
        knee=hip*.49+foot*.51+np.array([12+walk*13, -max(0,swing)*3])
        limb(hip+np.array([side*4,0]),knee,7,5,shade if side==-1 else boot)
        limb(knee,foot+np.array([0,-7]),5,3,boot)
        P([foot+[-4,-8],foot+[3,-9],foot+[8,-4],foot+[15,-2],foot+[14,1],foot+[-5,1]],"#1d2329")
    # Coat opens with acceleration; the lining, lapel and sleeves move separately.
    tail=walk*(18+7*cos(phase-.7))+10*sin(t*6)*reach*(1-pull)
    P([shoulder+[-11,-2],hip+[-9,-3],hip+[-28-tail,41+7*sin(phase)*walk],hip+[-7,32],hip+[8,20],shoulder+[12,0]],coat,INK)
    P([shoulder+[-4,0],hip+[-6,-1],hip+[-17-tail*.7,31],hip+[-9,16],shoulder+[8,0]],"#818984" if main else shade)
    P([shoulder+[0,-2],shoulder+[11,2],hip+[4,8],hip+[-6,5]],"#252c31")
    L([shoulder+[-6,1],shoulder+[-3,13],shoulder+[2,10],hip+[-4,0]],HIGHLIGHT if main else "#8e9990",1.6)
    limb(neck,head+[0,12],5,5,skin)
    # Visible profile changes with deliberate head tilt at the rope.
    face=[(-9,-11),(-4,-16),(4,-15),(9,-10),(8,-4),(12,1),(9,3),(8,9),(4,13),(-3,12),(-8,6),(-10,0)]
    P([head+point for point in face],skin,INK)
    hair=[(-11,2),(-14,-4),(-10,-14),(-2,-19),(7,-17),(11,-11),(7,-8),(9,-5),(4,-7),(1,-3),(-1,-7),(-5,4),(-7,8),(-8,4),(-10,9)]
    P([head+point for point in hair], "#e8e7dc" if main else "#3a3939",INK)
    if main:
        L([head+[-12,-3],head+[-7,-11],head+[0,-16]],"#acaea9")
        L([head+[3,-5],head+[8,-3]],INK,1.6)
        O(head+[6,-2],1.2,1,INK)
        if walk>.5: P([head+[6,6],head+[9,5],head+[8,8],head+[5,8]],INK)
        else: L([head+[6,7],head+[9,6]],INK,1)
        O(head+[-5,2],2,3,INK); O(head+[-5,2],.85,1.1,ACCENT)
        L([neck+[-6,2],neck+[3,3]],ACCENT,2)
    for side in (-1,1):
        a=shoulder+np.array([side*4,3])
        # Head-to-hip rope travel is visible in medium profile.
        target=np.array([(1113-x)/(direction*k),-190+pull*98+side*7])
        elbow_idle=a+np.array([-side*tog*(14+walk*8)-3,28+side*tog*4])
        hand_idle=elbow_idle+np.array([4+side*tog*walk*31,27-walk*(12+side*tog*10)])
        release=0.
        if main and side==1:
            release=ramp(t,10.67,11.58)
            target=target*(1-release)+(shoulder+np.array([61.,-9.+4*ramp(t,13.12,13.91)]))*release
        elif main and side==-1:
            # Lay the line on the stage cleat before she signals the photographer.
            target[0]-=direction*13*sin(pi*ramp(t,9.15,10.15))
            target[1]-=23*sin(pi*ramp(t,9.15,10.15))
        elbow=elbow_idle*(1-reach)+(a*.57+target*.43+[-13,11+pull*10])*reach
        hand=hand_idle*(1-reach)+target*reach
        if release: elbow=elbow*(1-release)+(a*.51+hand*.49+np.array([0,4]))*release
        limb(a,elbow,7 if main else 6,5,coat,INK)
        limb(elbow,hand,5,3.8,coat,INK)
        O(hand,3.9,4.8,skin)
        if release>.6: P([hand+[-2,3],hand+[3,3],hand+[5,-2],hand+[5,-13],hand+[2,-15],hand+[0,-13],hand+[-1,-7],hand+[-4,-10],hand+[-6,-8],hand+[-3,-1]],skin,INK)
        if main: L([elbow+[0,-2],hand+[-2,-6]],"#eee8d6",1.3)


def photographer(c,x,y,scale,t,delay):
    lower=ramp(t,11.61,12.85) if x==840 else ramp(t,6.9+delay,8.15+delay)
    s=scale
    def pt(xd,yd):return (x+xd*s,y+yd*s)
    def P(ps,fill): c.poly([pt(*p) for p in ps],fill,INK,1.2)
    def L(ps,fill,w): c.line([pt(*p) for p in ps],fill,w*s)
    def O(xd,yd,rx,ry,fill): X,Y=pt(xd,yd);c.oval(X,Y,rx*s,ry*s,fill)
    L([(-8,-79),(-24,-43),(-36,0)],INK,11)
    L([(5,-79),(26,-57),(19,0)],INK,11)
    P([(-18,-128),(-5,-138),(14,-130),(17,-80),(-16,-76),(-21,-94)],"#394346")
    O(1,-147,11,15,"#af947d")
    P([(-10,-141),(-12,-151),(-6,-161),(3,-164),(13,-158),(14,-150),(3,-152),(-1,-145)],"#22292e")
    cam=(21+lower*4,-144+lower*60)
    L([(-10,-121),(2,-102+lower*9),(cam[0]-8,cam[1]+5)],"#242e32",9)
    L([(10,-123),(27,-111+lower*15),(cam[0],cam[1]+5)],"#4b5351",8)
    dx,dy=cam
    P([(dx-12,dy-6),(dx+10,dy-6),(dx+10,dy+6),(dx-12,dy+6)],"#20282c")
    P([(dx+8,dy-4),(dx+20,dy-7),(dx+20,dy+4),(dx+8,dy+3)],"#343c3b")
    if not lower and any(abs(t-u-delay)<.035 for u in (.65,2.47,4.28,6.1)):
        O(dx+13,dy-8,6,3,"#fff5c7")


def stage_manager(c,t):
    # The operator takes the page, then extends a distinct flat palm above the runway.
    x,y=880,531
    lift=ramp(t,.38,1.12)*(1-.65*ramp(t,8,11))
    def P(pts,fill): c.poly([(x+a,y+b) for a,b in pts],fill,INK,1.5)
    def L(pts,fill,w): c.line([(x+a,y+b) for a,b in pts],fill,w)
    P([(-12,-86),(10,-87),(14,-48),(23,-1),(11,0),(-2,-48),(-10,-1),(-21,-1),(-16,-52)],"#333b3d")
    P([(-17,-139),(-4,-148),(11,-144),(20,-133),(14,-87),(-16,-84),(-21,-110)],"#a16c4d")
    c.oval(x-1,y-156,12,16,"#b58f73")
    P([(-14,-153),(-14,-165),(-8,-172),(3,-173),(13,-166),(13,-159),(2,-164)],"#33383a")
    L([(-14,-130),(-33,-114-29*lift),(-38,-112-74*lift)],"#bb8b67",9)
    handx,handy=-38,-112-74*lift
    P([(handx-4,handy+1),(handx-7,handy-5),(handx-8,handy-12),(handx-5,handy-14),(handx-2,handy-9),(handx+1,handy-15),(handx+5,handy-14),(handx+6,handy-3),(handx+3,handy+3)],"#dfb697")
    L([(11,-131),(23,-107),(1,-108)],"#8e654f",9)
    P([(-5,-115),(8,-115),(9,-105),(-5,-105)],INK)
    lit=max(0,1-abs(t-.32)/.31)
    c.oval(x+2,y-110,3+lit*5,2+lit*3,"#fa4c36" if lit>.03 else "#b44836")
    if lit>.48:
        L([(-12,-114),(-17,-117)],"#fee4a9",2)
        L([(13,-113),(20,-116)],"#fee4a9",2)


def draw(i):
    t=i/FPS
    x=actor_x(t)
    c=Camera(t,x)
    scene(c,t)
    for i,(xx,ss,delay) in enumerate([(360,.77,.15),(733,.85,.55),(875,.82,.78),(1089,.80,1.14),(1320,.83,1.35)]):
        stop=6.9+delay
        travel=min(t,stop)+min(.5,max(0,t-stop))*.38
        speed=1-ramp(t,stop,stop+.5)
        figure(c,xx-travel*33,528,ss,t,travel*5.9+i*1.6,-1,"slate" if i%2 else "tan",speed*.72)
    stage_manager(c,t)
    pull=ramp(t,5.42,7.17)
    reach=ramp(t,4.33,5.24)
    speed=(.6 if t<.7 else .6*(1-ramp(t,.70,1.13)))+ramp(t,1.13,1.84)*(1-ramp(t,3.94,4.83))
    direction=-1 if t<1.10 or t>=10.71 else 1
    # A gold fly line and dangling end explicitly connect her hands to the curtain.
    c.line([(1109,62),(1113,66),(1113,564+pull*31),(1116+4*sin(t*5)*pull,579+pull*33)],"#302a23",4.4)
    c.line([(1113,65),(1113,564+pull*31)],"#d9b97a",2.6)
    c.oval(1113,62,7,7,"#393b36")
    c.poly([(1105,480),(1120,478),(1121,487),(1104,488)],"#464941",INK)
    c.line([(1107,486),(1100,490)],"#686c62",3)
    figure(c,x,603,1.29,t,t*(8 if t<1.13 else 10),direction,"iris",speed,reach,pull)
    for xx,s,d in [(156,1.10,.38),(390,1.04,.12),(574,1.02,.6),(840,1.07,.18),(1390,1.2,.38)]:
        photographer(c,xx,692 if xx!=840 else 704,s,t,d)
    # Letterbox masks compose for a wide cinematic frame.
    c.im[:57]=color("#15191b"); c.im[663:]=color("#15191b")
    return c.im


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT) as scratch:
        outfile=Path(scratch)/"movement.mp4"
        args=["ffmpeg","-hide_banner","-loglevel","error","-f","rawvideo","-pix_fmt","bgr24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-ss","208.875","-t","14","-i",str(MASTER),"-map","0:v","-map","1:a","-c:v","libx264","-preset","fast","-crf","17","-pix_fmt","yuv420p","-c:a","aac","-b:a","256k","-t","14","-movflags","+faststart",str(outfile)]
        proc=subprocess.Popen(args,stdin=subprocess.PIPE)
        for i in range(336):
            proc.stdin.write(draw(i).tobytes())
        proc.stdin.close()
        if proc.wait(): raise RuntimeError("ffmpeg export failed")
        outfile.replace(ROOT/"movement.mp4")
