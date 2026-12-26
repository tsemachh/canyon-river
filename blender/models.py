# Canyon River, Blender edition: every model is built here with bpy, in the game's own axes (x right, y up, z toward the camera)
import bpy,bmesh,math,sys,struct,zlib,base64,json
from mathutils import Vector,Matrix
from mathutils.bvhtree import BVHTree
from math import sin,cos,pi,radians
def hexc(h):
    h=h.lstrip('#'); h=''.join(c*2 for c in h) if len(h)==3 else h
    f=lambda v:(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
    return tuple(f(int(h[i:i+2],16)/255) for i in(0,2,4))
class Model:
    def __init__(s,name,ao=3,dark=.38): s.n=name;s.parts=[];s.ao=ao;s.dark=dark
    def add(s,bm,col,mat=None,cuts=(),bevel=0,seg=2,sub=0,angle=35,mirror=False):
        for co,no in cuts:
            bmesh.ops.bisect_plane(bm,geom=bm.verts[:]+bm.edges[:]+bm.faces[:],plane_co=co,plane_no=no,dist=1e-5)
        me=bpy.data.meshes.new(s.n);bm.normal_update();bm.to_mesh(me);bm.free()
        ob=bpy.data.objects.new(s.n,me);bpy.context.collection.objects.link(ob)
        if bevel: m=ob.modifiers.new('b','BEVEL');m.width=bevel;m.segments=seg;m.limit_method='ANGLE';m.angle_limit=radians(30)
        if sub: m=ob.modifiers.new('s','SUBSURF');m.levels=sub;m.render_levels=sub
        dg=bpy.context.evaluated_depsgraph_get();ev=bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        bpy.data.objects.remove(ob)
        if mat: ev.transform(mat)
        ev.shade_smooth();ev.set_sharp_from_angle(angle=radians(angle))
        s.parts.append((ev,col))
        if mirror:
            e2=ev.copy();e2.transform(Matrix.Scale(-1,4,(1,0,0)));e2.flip_normals();s.parts.append((e2,col))
        return s
    def bake(s,rays=56):
        P=[];N=[];C=[];F=[]
        for me,col in s.parts:
            me.calc_loop_triangles();cn=me.corner_normals
            cc={}
            for t in me.loop_triangles:
                f=me.polygons[t.polygon_index]
                c=cc.get(f.index)
                if c is None: c=cc[f.index]=hexc(col(f.center,f.normal) if callable(col) else col)
                tri=[]
                for l,v in zip(t.loops,t.vertices):
                    P.append(me.vertices[v].co.copy());N.append(cn[l].vector.copy());C.append(c);tri.append(len(P)-1)
                F.append(tri)
        bvh=BVHTree.FromPolygons(P,F)
        dirs=[]
        for i in range(rays):
            u=(i+.5)/rays;r=math.sqrt(u);a=i*2.39996;dirs.append((r*cos(a),r*sin(a),math.sqrt(1-u)))
        key={};V=[];I=[]
        for i in range(len(P)):
            p,n,c=P[i],N[i],C[i]
            k=(round(p.x,3),round(p.y,3),round(p.z,3),round(n.x,1),round(n.y,1),round(n.z,1),c)
            j=key.get(k)
            if j is None:
                t=n.orthogonal().normalized();b=n.cross(t);h=0
                for x,y,z in dirs:
                    d=t*x+b*y+n*z;hit=bvh.ray_cast(p+n*.03+d*.01,d,s.ao)
                    if hit[0] is not None: h+=1-(hit[3]/s.ao)**1.0
                a=1-h/rays; a=s.dark+(1-s.dark)*min(1,a*1.12)
                j=key[k]=len(V);V.append((p,n,tuple(min(1,q*a) for q in c)))
            I.append(j)
        I=[t for i in range(0,len(I),3) for t in I[i:i+3] if len(set(I[i:i+3]))==3]
        s.V,s.I=V,I;return s
# ---- shape helpers
def T(x=0,y=0,z=0,rx=0,ry=0,rz=0,sx=1,sy=1,sz=1):
    return Matrix.Translation((x,y,z))@Matrix.Rotation(rz,4,'Z')@Matrix.Rotation(ry,4,'Y')@Matrix.Rotation(rx,4,'X')@Matrix.Diagonal((sx,sy,sz,1))
def ring(rx,ry,n,p=2,phase=0):
    o=[]
    for i in range(n):
        a=2*pi*i/n+phase;c,s_=cos(a),sin(a);o.append((rx*math.copysign(abs(c)**(2/p),c),ry*math.copysign(abs(s_)**(2/p),s_)))
    return o
def loft(secs,n=14,cap=True):   # secs: (z,cx,cy,rx,ry[,power])
    bm=bmesh.new();rs=[]
    for q in secs:
        z,x,y,rx,ry=q[:5];p=q[5] if len(q)>5 else 2
        rs.append([bm.verts.new((x+a,y+b,z)) for a,b in ring(rx,ry,n,p)])
    for a,b in zip(rs,rs[1:]):
        for i in range(n): bm.faces.new((a[i],a[(i+1)%n],b[(i+1)%n],b[i]))
    if cap: bm.faces.new(rs[0][::-1]);bm.faces.new(rs[-1])
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces);return bm
def wing(secs,foil=7):          # secs: (x,y,z_front,z_back,thickness): a real aerofoil between them
    bm=bmesh.new();rs=[]
    for x,y,z0,z1,th in secs:
        up=[];dn=[]
        for i in range(foil+1):
            u=(i/foil)**1.4;t=th*.5*(2.6*math.sqrt(u)-1.1*u-1.5*u*u) if 0<u<1 else 0
            up.append((x,y+t,z0+(z1-z0)*u));dn.append((x,y-t*.7,z0+(z1-z0)*u))
        rs.append([bm.verts.new(v) for v in up+dn[-2:0:-1]])
    n=len(rs[0])
    for a,b in zip(rs,rs[1:]):
        for i in range(n): bm.faces.new((a[i],a[(i+1)%n],b[(i+1)%n],b[i]))
    bm.faces.new(rs[0]);bm.faces.new(rs[-1]);bmesh.ops.recalc_face_normals(bm,faces=bm.faces);return bm
def box(w,h,d):
    bm=bmesh.new();bmesh.ops.create_cube(bm,size=1,matrix=Matrix.Diagonal((w,h,d,1)));return bm
def cyl(r,h,n=14,r2=None):      # along y
    bm=bmesh.new();bmesh.ops.create_cone(bm,cap_ends=True,segments=n,radius1=r,radius2=r if r2 is None else r2,depth=h,matrix=Matrix.Rotation(-pi/2,4,'X'));return bm
def ball(r,u=14,v=9):
    bm=bmesh.new();bmesh.ops.create_uvsphere(bm,u_segments=u,v_segments=v,radius=r);bmesh.ops.rotate(bm,verts=bm.verts,matrix=Matrix.Rotation(pi/2,3,'X'));return bm
def ringt(R,r,n=20,k=6):
    bm=bmesh.new();q=[[bm.verts.new(((R+r*cos(b))*cos(a),r*sin(b),(R+r*cos(b))*sin(a))) for b in [2*pi*j/k for j in range(k)]] for a in [2*pi*i/n for i in range(n)]]
    for i in range(n):
        for j in range(k): bm.faces.new((q[i][j],q[i][(j+1)%k],q[(i+1)%n][(j+1)%k],q[(i+1)%n][j]))
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces);return bm
def rod(a,b,r,n=6):
    a,b=Vector(a),Vector(b);d=b-a;bm=cyl(r,d.length,n);bm.transform(Matrix.Translation((a+b)/2)@Vector((0,1,0)).rotation_difference(d).to_matrix().to_4x4());return bm
X=(1,0,0);Y=(0,1,0);Z=(0,0,1)
out=[]
# ---- the player's jet, nose at -z
SAND,OCH,WHT,DK='#fff478','#ffc21e','#f2f2f2','#2a2632'
def jet():
    m=Model('ship',2.4,.42)
    body=lambda c,n:'#5b5a62' if c.z<-4.15 else ('#f5903a' if -3.25<c.z<-2.95 else (OCH if (c.z>.7 and c.y>.2 and abs(c.x)<.34) else SAND))
    m.add(loft([(-4.75,0,-.05,.02,.02),(-4.2,0,-.03,.13,.12),(-3.25,0,0,.34,.3),(-2.95,0,.01,.39,.35),(-2,0,.06,.54,.5),(-1,0,.08,.66,.55),(0,0,.05,.8,.52,2.5),(1.2,0,.03,.88,.48,2.8),(2.3,0,0,.86,.42,3),(3,0,0,.8,.36,3)],20),body,cuts=[((.34,0,0),X),((-.34,0,0),X),((0,0,.7),Z)],angle=50)
    m.add(loft([(-1.75,.82,-.12,.22,.26,4),(-1.2,.86,-.12,.28,.31,4),(.4,.84,-.12,.32,.33,4),(2.2,.66,-.05,.3,.32,3)],14),lambda c,n:'#17141d' if c.z<-1.7 else SAND,mirror=True,angle=50)          # intakes
    st=lambda c,n:WHT if abs(c.x)>3.25 else ('#f5903a' if 2.95<abs(c.x)<=3.25 else (OCH if (c.z>1.55) else SAND))
    m.add(wing([(.6,.02,-1.7,2.35,.3),(1.5,.03,-.55,2.35,.24),(2.95,.04,.95,2.4,.15),(3.25,.04,1.27,2.42,.13),(3.95,.05,1.95,2.45,.07)]),st,cuts=[((0,0,1.55),Z)],mirror=True,angle=40)
    m.add(wing([(.45,.2,-2.55,-1.6,.12),(1.75,.26,-1.75,-1.35,.05)],5),OCH,mirror=True,angle=40)     # canards
    fin=wing([(0,0,1.0,3.05,.16),(.9,0,1.75,3.15,.1),(1.75,0,2.45,3.3,.05)],6)
    m.add(fin,lambda c,n:WHT if c.y>1.55 else ('#f5903a' if c.y>1.38 else OCH),mat=T(.72,.28,0,0,0,pi/2-.3),mirror=True,cuts=[((1.15,0,0),X),((1.32,0,0),X)],angle=40)
    m.add(wing([(.7,-.02,2.2,3.35,.12),(1.75,-.02,2.85,3.5,.05)],5),OCH,mirror=True,angle=40)
    m.add(cyl(.4,.75,16,.32),DK,mat=T(.5,0,3.15,pi/2),bevel=.03,mirror=True)
    m.add(ringt(.33,.05,16,6),'#8b8794',mat=T(.5,0,3.5,pi/2),mirror=True)
    m.add(loft([(-.9,4.02,.05,.02,.02),(-.55,4.02,.05,.08,.08),(1.9,4.02,.05,.08,.08),(2.05,4.02,.05,.04,.04)],8),lambda c,n:'#e8402c' if c.z<-.5 else WHT,mirror=True)
    m.add(loft([(-.3,2.15,-.26,.02,.02),(.05,2.15,-.26,.1,.1),(2,2.15,-.26,.1,.1),(2.15,2.15,-.26,.05,.05)],8),lambda c,n:'#e8402c' if c.z<.1 else '#d8d6cf',mirror=True)
    m.add(loft([(-.75,0,.5,.1,.06),(.2,0,.55,.16,.13),(1.6,0,.5,.12,.1),(2.9,0,.4,.05,.05)],10),OCH)
    m.add(ringt(.44,.045,20,5),SAND,mat=T(0,.4,-1.72,pi/2,0,0,1,1,1)@T(0,0,0,0,0,0,1,1,.9))
    return m
def boat():
    m=Model('boat',2.6)
    hull=lambda c,n:('#f2e8d0' if .98<c.y<1.16 else ('#3f9a4a' if c.y>.5 else '#b3202c')) if n.y<.8 else '#c98a4a'
    secs=[(-4.7,0,1.05,.04,.35),(-4.1,0,.85,.42,.55,2.2),(-2.8,0,.72,1.12,.62,2.8),(-1,0,.68,1.6,.66,3.4),(1.5,0,.68,1.66,.66,3.8),(3.2,0,.7,1.45,.62,3.8),(3.5,0,.72,1.35,.55,3.8)]
    m.add(loft(secs,22),hull,cuts=[((0,.5,0),Y),((0,.98,0),Y),((0,1.16,0),Y)],angle=45)
    cab=lambda c,n:'#2b6f8f' if (1.98<c.y<2.42 and abs(n.y)<.5) else ('#e8402c' if n.y>.6 else '#f4f1e6')
    m.add(box(1.95,1.35,2.3),cab,mat=T(0,1.95,.95),cuts=[((0,.03,0),Y),((0,.47,0),Y)],bevel=.1)
    m.add(box(1.5,.7,1.2),lambda c,n:'#2b6f8f' if (2.72<c.y<3 and abs(n.y)<.5) else ('#ff831f' if n.y>.6 else '#f4f1e6'),mat=T(0,2.92,1.05),cuts=[((0,-.2,0),Y),((0,.1,0),Y)],bevel=.08)
    m.add(cyl(.28,1,12,.24),lambda c,n:'#14141a' if c.y>3.05 else '#e8402c',mat=T(0,2.8,2.45,-.15),cuts=[((0,.2,0),Y)],bevel=.03)
    m.add(cyl(.62,.5,14,.5),'#4a5a68',mat=T(0,1.55,-1.7),bevel=.06)
    m.add(rod((.17,1.68,-1.9),(.17,1.95,-3.5),.08),'#28333f');m.add(rod((-.17,1.68,-1.9),(-.17,1.95,-3.5),.08),'#28333f')
    m.add(rod((0,3.2,1.2),(0,4.8,1.3),.055),'#28333f');m.add(box(1.1,.08,.18),'#d7dbe0',mat=T(0,4.15,1.26,0,.6));m.add(rod((-.5,3.9,1.25),(.5,3.9,1.25),.035),'#28333f')
    for z in(-.6,2.6): m.add(ringt(.27,.085,14,6),'#ff831f',mat=T(1.62 if z<0 else 1.5,1.35,z,0,0,pi/2),mirror=True)
    rail=[(.55,-3.7),(1.2,-2.4),(1.5,-1),(1.55,.6),(1.5,2.2),(1.3,3.3)]
    for a,b in zip(rail,rail[1:]): m.add(rod((a[0],1.72,a[1]),(b[0],1.72,b[1]),.035,5),'#f4f1e6',mirror=True)
    for x,z in rail: m.add(rod((x,1.2,z),(x,1.73,z),.035,5),'#f4f1e6',mirror=True)
    return m
def heli():
    m=Model('heli',2.4)
    G='#3fd06e';g2='#2a9a50';GL='#8fe0f2'
    f=lambda c,n:GL if (c.z>.55 and c.y>-.12) else (g2 if c.y<-.42 else ('#ffd84a' if -.42<=c.y<-.27 else G))
    m.add(loft([(-2.1,0,.35,.2,.24),(-1.5,0,.22,.62,.7),(-.6,0,.08,.98,1.0,2.4),(.55,0,.02,1.02,1.02,2.4),(1.3,0,-.08,.84,.86,2.2),(1.85,0,-.2,.5,.55),(2.05,0,-.25,.2,.24)],20),f,cuts=[((0,-.42,0),Y),((0,-.27,0),Y),((0,-.12,0),Y),((0,0,.55),Z)],angle=60)
    for x in(0,): m.add(loft([(.5,0,.05,.06,1.06),(2.06,0,-.2,.05,.4)],8),G)
    m.add(rod((-.97,.35,.95),(.97,.35,.95),.05),G)
    m.add(loft([(-1.7,0,1.0,.3,.2),(-.9,0,1.08,.5,.36,2.6),(.4,0,1.05,.44,.32,2.6),(.8,0,1,.3,.2)],14),lambda c,n:'#17141d' if (c.z>.7 or c.z<-1.65) else g2)
    m.add(loft([(-4.7,0,.42,.13,.16),(-3,0,.36,.23,.27),(-1.7,0,.3,.42,.46)],12),lambda c,n:'#ffd84a' if -4.1<c.z<-3.6 else G,cuts=[((0,0,-4.1),Z),((0,0,-3.6),Z)])
    m.add(wing([(0,0,.5,-.35,.12),(1.2,0,-.35,-.8,.06)],5),'#ffd84a',mat=T(0,.45,-4.45,0,0,pi/2),angle=40)
    m.add(wing([(.1,.42,-3.75,-4.25,.09),(1.05,.42,-3.95,-4.3,.05)],5),'#ffd84a',mirror=True,angle=40)
    m.add(cyl(.55,.04,18),'#e9dccb',mat=T(.2,.75,-4.65,0,0,pi/2));m.add(cyl(.09,.2,8),'#222',mat=T(.2,.75,-4.65,0,0,pi/2))
    m.add(cyl(.1,.6,10),'#222',mat=T(0,1.45,0));m.add(ball(.2,10,6),'#444',mat=T(0,1.7,0,sy=.7))
    m.add(rod((.9,-1.32,-1.3),(.9,-1.32,1.4),.07),'#222',mirror=True);m.add(rod((.9,-1.32,1.4),(.9,-1.08,1.75),.07),'#222',mirror=True)
    for z in(-.7,.7): m.add(rod((.5,-.75,z),(.9,-1.32,z),.055),'#222',mirror=True)
    m.add(loft([(-.5,1.25,-.35,.17,.17),(.75,1.25,-.35,.19,.19)],10),lambda c,n:'#17141d' if abs(n.z)>.8 else '#4a5a68',mirror=True);m.add(box(.5,.08,.5),g2,mat=T(1,-.28,.1),mirror=True)
    return m
def raid():
    m=Model('raid',2.2);S,B='#c9ccd6','#2b3fe0'
    m.add(loft([(3.1,0,0,.02,.02),(2.5,0,.02,.16,.15),(1.5,0,.05,.36,.34),(.3,0,.06,.5,.42),(-1,0,.03,.54,.4,2.6),(-2.2,0,0,.42,.34,2.4),(-2.6,0,0,.34,.3)],16),lambda c,n:'#17141d' if c.z<-2.55 else ('#e8402c' if c.z>2.45 else (B if 1.3<c.z<1.65 else S)),cuts=[((0,0,1.3),Z),((0,0,1.65),Z)],angle=50)
    m.add(loft([(1.95,0,.24,.1,.06),(1.3,0,.38,.23,.2),(.5,0,.42,.22,.19),(-.2,0,.36,.1,.08)],12),'#123c4a')
    m.add(wing([(.35,.03,1.35,-1.5,.24),(2.2,.04,-.55,-1.85,.13),(3.15,.05,-1.55,-2.15,.06)],6),lambda c,n:B if abs(c.x)>2.2 else S,mirror=True,angle=40)
    m.add(wing([(0,0,-.7,-2.5,.14),(1.45,0,-1.9,-2.75,.06)],5),lambda c,n:B if c.y>1.05 else S,mat=T(0,.25,0,0,0,pi/2),cuts=[((.85,0,0),X)],angle=40)
    m.add(wing([(.3,0,-1.7,-2.5,.1),(1.35,0,-2.25,-2.7,.05)],5),B,mirror=True,angle=40)
    m.add(loft([(.95,.5,-.08,.15,.2,3),(-.6,.46,-.05,.2,.24,3)],10),lambda c,n:'#17141d' if n.z>.8 else S,mirror=True)
    m.add(loft([(.4,1.7,-.2,.02,.02),(.15,1.7,-.2,.08,.08),(-1.4,1.7,-.2,.08,.08)],8),'#e8402c',mirror=True)
    return m
def balloon():
    m=Model('balloon',3,.5);cols=['#ff831f','#adb0e0','#64ac3e','#ff831f','#d64ddb','#64ac3e'];n=12;bm=bmesh.new();prof=[(.62,.55),(1.0,1.15),(1.62,2.0),(2.2,2.95),(2.48,3.75),(2.42,4.55),(2.02,5.35),(1.3,5.95),(.55,6.2)];rs=[]
    K=4
    for r,y in prof: rs.append([bm.verts.new(((r*(1+.045*sin(pi*((i%K)/K))))*cos(2*pi*i/(n*K)),y,(r*(1+.045*sin(pi*((i%K)/K))))*sin(2*pi*i/(n*K)))) for i in range(n*K)])
    N=n*K;fc=[]
    for a,b in zip(rs,rs[1:]):
        for i in range(N): bm.faces.new((a[i],b[i],b[(i+1)%N],a[(i+1)%N]))
    bm.faces.new(rs[-1][::-1]);bmesh.ops.recalc_face_normals(bm,faces=bm.faces)
    def c(co,nn):
        if co.y>5.95: return '#ff831f'
        if 3.75<co.y<4.55: return '#eed742'
        return cols[int(((math.atan2(co.z,co.x)/(2*pi))%1)*n)%6]
    m.add(bm,c,angle=80)
    m.add(ringt(.62,.05,20,5),'#a33f29',mat=T(0,.55,0))
    bk=lambda co,nn:'#7a3a16' if (co.y>-.22 or int((co.y+2)*7)%2) else '#b8682e'
    m.add(cyl(.5,.85,12,.6),bk,mat=T(0,-.6,0),cuts=[((0,y*.143,0),Y) for y in range(-2,3)],bevel=.03);m.add(ringt(.61,.07,16,6),'#5a2010',mat=T(0,-.17,0))
    for a in range(6): m.add(rod((.57*cos(a*pi/3),-.2,.57*sin(a*pi/3)),(.62*cos(a*pi/3),.58,.62*sin(a*pi/3)),.025,4),'#5a2010')
    return m
def depot():
    m=Model('depot',3.4,.4);P,W='#c632cc','#dcdcdc'
    m.add(box(8.6,.9,27),lambda c,n:'#ffd84a' if (n.y>.7 and abs(c.x)>3.95) else '#34343e',mat=T(0,.15,0),bevel=.16,cuts=[((3.95,0,0),X),((-3.95,0,0),X)]+[((0,0,z*3),Z) for z in range(-4,5)])
    ca=lambda c,n:P if int((c.z+13)/5.2)%2==0 else W
    for x in(-2,2):
        m.add(loft([(-12.9,x,2.25,.35,.35),(-12.6,x,2.25,1.05,1.05),(-12.1,x,2.25,1.5,1.5),(-11.4,x,2.25,1.66,1.66),(11.4,x,2.25,1.66,1.66),(12.1,x,2.25,1.5,1.5),(12.6,x,2.25,1.05,1.05),(12.9,x,2.25,.35,.35)],22),ca,cuts=[((0,0,-13+5.2*i),Z) for i in range(1,5)]+[((0,0,z*2.6),Z) for z in range(-4,5)],angle=50)
        for z in(-9.2,-3.1,3.1,9.2):
            r=ringt(1.68,.09,22,5);m.add(r,'#55505c',mat=T(x,2.25,z,pi/2));m.add(box(2.6,1.3,.5),'#55505c',mat=T(x,.95,z),bevel=.08)
        m.add(cyl(.42,.5,12),'#ffd84a',mat=T(x,4.0,-5.2),bevel=.06);m.add(cyl(.42,.5,12),'#ffd84a',mat=T(x,4.0,5.2),bevel=.06)
    m.add(box(1.1,.14,24),'#9a97a4',mat=T(0,3.35,0),bevel=.03,cuts=[((0,0,z*3),Z) for z in range(-3,4)])
    for z in range(-10,11,5):
        for s in(-.52,.52): m.add(rod((s,3.35,z),(s,4.2,z),.05,5),'#ffd84a')
    for s in(-.52,.52): m.add(rod((s,4.2,-10),(s,4.2,10),.05,5),'#ffd84a')
    m.add(rod((-2,4.2,5.2),(2,4.2,5.2),.13,8),'#e8402c');m.add(rod((-2,4.2,-5.2),(2,4.2,-5.2),.13,8),'#e8402c')
    for z in(-11,-3.7,3.7,11): m.add(cyl(.45,.34,12),'#14141a',mat=T(4.35,.25,z,0,0,pi/2),bevel=.08,mirror=True)
    return m
def bridge():
    m=Model('bridge',4.5,.36);ST,S2,SN='#c06a1e','#8a4512','#a58a72'
    dk=lambda c,n:('#ffd84a' if abs(c.z)<.22 else ('#f4f4f4' if 2.75<abs(c.z)<2.98 else '#6c6c74')) if n.y>.7 else S2
    m.add(box(64,1.5,7.6),dk,mat=T(0,9.35,0),cuts=[((0,0,z),Z) for z in(-2.98,-2.75,-.22,.22,2.75,2.98)]+[((x*4.3,0,0),X) for x in range(-7,8)])
    for i in range(-3,4):
        x=i*8.6
        m.add(loft([(-6.4,0,0,1.75,2.5,5),(-5.4,0,0,1.45,2.15,5),(4.2,0,0,1.05,1.75,5),(4.9,0,0,1.5,2.3,5),(5.4,0,0,1.5,2.3,5)],16),lambda c,n:SN if int(c.y*1.1+20)%2 else '#8d745f',mat=T(x,3.3,0)@Matrix.Rotation(-pi/2,4,'X'),cuts=[((0,0,-5+j*.95),Z) for j in range(10)],angle=40)
        for z in(-3.35,3.35):
            m.add(rod((x,10,z),(x,15.3,z),.24,4),ST)
            if i<3:
                m.add(rod((x,10.2,z),(x+4.3,15.2,z),.2,4),ST);m.add(rod((x+4.3,15.2,z),(x+8.6,10.2,z),.2,4),ST);m.add(rod((x+4.3,10,z),(x+4.3,15.3,z),.13,4),S2)
        m.add(rod((x,15.3,-3.35),(x,15.3,3.35),.16,4),ST);m.add(ball(.34,8,6),'#ffd84a',mat=T(x,15.75,-3.35))
    for z in(-3.35,3.35):
        m.add(box(64,.55,.55),ST,mat=T(0,15.3,z),bevel=.08,cuts=[((x*8.6,0,0),X) for x in range(-3,4)]);m.add(box(64,.6,.5),ST,mat=T(0,10.35,z),bevel=.08,cuts=[((x*8.6,0,0),X) for x in range(-3,4)])
    for i in range(-3,3):      # arches between the piers
        x=i*8.6+4.3;pts=[(x+4.0*cos(pi-a),5.6+2.9*sin(a)) for a in [pi*j/8 for j in range(9)]]
        for p,q in zip(pts,pts[1:]): m.add(rod((p[0],p[1],3),(q[0],q[1],3),.3,4),S2);m.add(rod((p[0],p[1],-3),(q[0],q[1],-3),.3,4),S2)
    return m
def tree():
    import random as R;R.seed(4);m=Model('tree',1.4,.34)
    m.add(loft([(0,0,0,.2,.2),(.7,.02,.02,.13,.13),(1.5,.05,0,.1,.1)],6),'#5a2f14',mat=Matrix.Rotation(-pi/2,4,'X'))
    for i,(x,y,z,r) in enumerate([(0,2.35,0,.78),(.55,1.95,.15,.6),(-.5,1.9,.25,.62),(.05,1.85,-.55,.6),(.1,1.8,.6,.52)]):
        bm=bmesh.new();bmesh.ops.create_icosphere(bm,subdivisions=2,radius=r)
        for v in bm.verts: v.co*=1+R.uniform(-.13,.13)
        m.add(bm,lambda c,n,i=i:['#2f9444','#1f6e31'][int(n.y<.15)] if i%2 else ['#3aa64c','#237a36'][int(n.y<.15)],mat=T(x,y,z,sy=.86),angle=60)
    return m
def house():
    m=Model('house',1.6,.42)
    m.add(box(3.4,2,2.6),lambda c,n:'#c9b48c' if c.y<.28 else '#e6dab4',mat=T(0,1,0),bevel=.05,cuts=[((0,-.72,0),Y)])
    bm=bmesh.new();a=[bm.verts.new(v) for v in((-1.95,1.85,1.65),(-1.95,1.85,-1.65),(-1.95,3.35,0),(1.95,1.85,1.65),(1.95,1.85,-1.65),(1.95,3.35,0))]
    for f in((0,2,1),(3,4,5),(0,3,5,2),(1,2,5,4),(0,1,4,3)): bm.faces.new([a[i] for i in f])
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces)
    m.add(bm,lambda c,n:('#c8301c' if int((c.y-1.85)*4.2)%2 else '#a83222') if abs(n.x)<.5 else '#e6dab4',cuts=[((0,1.85+.238*i,0),Y) for i in range(1,7)],angle=30)
    m.add(box(.5,1.3,.5),lambda c,n:'#3a2018' if n.y>.8 else '#a86a4a',mat=T(.95,3.15,-.5),bevel=.04);m.add(box(.72,1.25,.1),'#5a2a14',mat=T(0,.63,1.32),bevel=.03)
    for x in(-1.1,1.1): m.add(box(.8,.75,.08),'#ffffff',mat=T(x,1.15,1.31));m.add(box(.62,.57,.1),'#2b6fe0',mat=T(x,1.15,1.33))
    return m
ALL=[f().bake() for f in(jet,boat,heli,raid,balloon,depot,bridge,tree,house)]
blob=b'';meta={}
for m in ALL:
    R=max(max(abs(q) for q in v[0]) for v in m.V)
    pos=b''.join(struct.pack('<3h',*[round(q/R*32767) for q in v[0]]) for v in m.V)
    if len(m.V)%2: pos+=b'\0'*0
    nor=b''.join(struct.pack('<3b',*[max(-127,min(127,round(q*127))) for q in v[1]]) for v in m.V)
    col=b''.join(struct.pack('<3B',*[round(255*math.sqrt(q)) for q in v[2]]) for v in m.V)
    idx=struct.pack(f'<{len(m.I)}H',*m.I)
    meta[m.n]=[len(m.V),len(m.I),round(R,5)];blob+=pos+nor+col+idx
    print(m.n,'verts',len(m.V),'tris',len(m.I)//3,'size',[round(max(v[0][k] for v in m.V)-min(v[0][k] for v in m.V),1) for k in range(3)],'ymin',round(min(v[0].y for v in m.V),2))
c=zlib.compressobj(9,zlib.DEFLATED,-15);z=c.compress(blob)+c.flush()
json.dump({'meta':meta,'b64':base64.b64encode(z).decode()},open('models.json','w'));print('raw',len(blob),'packed b64',len(z)*4//3)
# scene for looking at them
if 'render' in sys.argv:
    sc=bpy.context.scene
    for o in list(sc.objects): bpy.data.objects.remove(o)
    lay={'ship':(-12,1.6,3,0,2),'heli':(-3.4,2.0,3,2.6,1.4),'raid':(5,1.6,3,2.7,1.5),'boat':(13,0,3,-.5,1.2),'balloon':(-14,1.2,-9,0,1.1),'depot':(16,0,-14,.9,.62),'bridge':(0,-1,-24,0,.75),'house':(-7,0,-6,.4,1.4),'tree':(-3.5,0,-6,0,1.7)}
    mt=bpy.data.materials.new('v');mt.use_nodes=True;b=mt.node_tree.nodes['Principled BSDF'];vc=mt.node_tree.nodes.new('ShaderNodeVertexColor');vc.layer_name='c';mt.node_tree.links.new(vc.outputs[0],b.inputs['Base Color']);b.inputs['Roughness'].default_value=.42
    G2B=Matrix.Rotation(pi/2,4,'X')
    for m in ALL:
        me=bpy.data.meshes.new(m.n);me.from_pydata([v[0] for v in m.V],[],[m.I[i:i+3] for i in range(0,len(m.I),3)]);ca=me.color_attributes.new('c','FLOAT_COLOR','POINT')
        for i,v in enumerate(m.V): ca.data[i].color=(*v[2],1)
        me.shade_smooth();me.normals_split_custom_set_from_vertices([v[1] for v in m.V]);me.materials.append(mt)
        x,y,z,r,k=lay[m.n];o=bpy.data.objects.new(m.n,me);sc.collection.objects.link(o);o.matrix_world=G2B@T(x,y,z,0,r,0,k,k,k)
    bpy.ops.mesh.primitive_plane_add(size=400,location=(0,0,-.2));g=bpy.context.object;gm=bpy.data.materials.new('w');gm.use_nodes=True;gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(.03,.05,.7,1);gm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value=.25;g.data.materials.append(gm)
    w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[0].default_value=(.55,.7,1,1);w.node_tree.nodes['Background'].inputs[1].default_value=.7
    s=bpy.data.objects.new('s',bpy.data.lights.new('s','SUN'));s.data.energy=4;s.data.angle=.03;s.rotation_euler=(radians(45),radians(-25),radians(20));sc.collection.objects.link(s)
    cam=bpy.data.objects.new('c',bpy.data.cameras.new('c'));sc.collection.objects.link(cam);sc.camera=cam;cam.location=(0,-26,17);cam.data.lens=33;cam.rotation_euler=(Vector((0,4,1.5))-cam.location).to_track_quat('-Z','Y').to_euler()
    sc.render.engine='CYCLES';sc.cycles.samples=24;sc.cycles.use_denoising=True;sc.render.resolution_x=1500;sc.render.resolution_y=850;sc.view_settings.view_transform='Standard';sc.render.filepath='/home/claude/cb/look.png';bpy.ops.render.render(write_still=True)
