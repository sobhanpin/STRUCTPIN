"""ساختار کامل مدل برای آزمون‌های تبادل و گزارش (داده‌های آزمایشی؛ هیچ مقدار رسمی نیست)."""
from structpin.services.space_project import SpaceProject
def full_model():
    p = SpaceProject("Full model")
    p.add_grid("x","G1",0.0); p.add_grid("x","G2",6.0); p.add_grid("y","A",0.0); p.add_level("L1",3.0); p.add_level("L0",0.0)
    p.add_material("S275",E=200e9,nu=0.3,alpha=1.2e-5,rho=7850.0)
    p.add_section("IPE",A=0.00285,Iy=1.94e-5,Iz=1.42e-6,J=6.98e-8)
    p.add_node_at_grid("c1","G1","A","L0"); p.add_node_at_grid("b1","G1","A","L1"); p.add_node("b2",6.0,0.0,3.0)
    p.add_member("col","c1","b1",material="S275",section="IPE")
    p.add_member("beam","b1","b2",material="S275",section="IPE")
    p.set_restraint("c1",ux=True,uy=True,uz=True,rx=True,ry=True,rz=True)
    p.add_load_case("DL"); p.add_load_case("LL")
    p.add_nodal_load("DL","b1",fz=-1500.0,mx=10.0)
    p.add_member_udl("DL","beam",qz=-800.0)
    p.add_member_point("LL","beam",2.0,py=-300.0)
    p.add_combination("ULS",{"DL":1.35,"LL":1.5})
    p.set_steel_member("beam",section="IPE",material="S275",effective_length_y=6.0,effective_length_z=6.0,lateral_brace_z=True)
    return p
