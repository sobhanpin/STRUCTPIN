"""Reference and regression tests for the DKT thin-plate element."""
import math
import unittest

from structpin.fem.plate_dkt import triangle_dkt_bending_stiffness, triangle_dkt_bending_response
from structpin.model.structural_model import ModelError


class DKTPlateTest(unittest.TestCase):
    def setUp(self):
        self.coords=((0.0,0.0),(2.0,0.0),(0.0,1.0))
        self.kw=dict(elastic_modulus=30.0e9,poisson_ratio=0.2,thickness=0.15)

    def test_stiffness_is_finite_symmetric_and_9_by_9(self):
        k=triangle_dkt_bending_stiffness(self.coords,**self.kw)
        self.assertEqual((len(k),len(k[0])),(9,9))
        for i in range(9):
            for j in range(9):
                self.assertTrue(math.isfinite(k[i][j]))
                self.assertAlmostEqual(k[i][j],k[j][i],delta=1e-8*max(1.0,abs(k[i][j])))

    def test_three_rigid_plate_modes_have_zero_energy(self):
        k=triangle_dkt_bending_stiffness(self.coords,**self.kw)
        # w = a + b*x + c*y; theta_x = dw/dy, theta_y = -dw/dx.
        modes=((1,0,0,1,0,0,1,0,0),
               (0,1,0,0,1,0,1,1,0),
               (0,0,-1,2,0,-1,0,0,-1))
        for mode in modes:
            ku=[sum(k[i][j]*mode[j] for j in range(9)) for i in range(9)]
            self.assertLess(max(abs(v) for v in ku),1e-6)

    def test_constant_curvature_patch_is_recovered(self):
        # w = 0.5*kx*x^2 + 0.5*ky*y^2 + kxy*x*y
        # theta_x = dw/dy; theta_y = -dw/dx.
        kx,ky,kxy=2.0e-5,-1.0e-5,0.5e-5
        u=[]
        for x,y in self.coords:
            w=0.5*kx*x*x+0.5*ky*y*y+kxy*x*y
            tx=ky*y+kxy*x
            ty=-(kx*x+kxy*y)
            u.extend((w,tx,ty))
        curvature,_=triangle_dkt_bending_response(
            self.coords,u,**self.kw,natural_coordinates=(1/3,1/3)
        )
        for actual,expected in zip(curvature,(kx,ky,2.0*kxy)):
            self.assertAlmostEqual(actual,expected,delta=1e-10)

    def test_reversing_node_order_preserves_permuted_stiffness(self):
        k1=triangle_dkt_bending_stiffness(self.coords,**self.kw)
        reverse=(self.coords[0],self.coords[2],self.coords[1])
        k2=triangle_dkt_bending_stiffness(reverse,**self.kw)
        p=(0,1,2,6,7,8,3,4,5)
        for i in range(9):
            for j in range(9):
                self.assertAlmostEqual(k1[i][j],k2[p[i]][p[j]],delta=1e-7*max(1.0,abs(k1[i][j])))

    def test_invalid_geometry_and_response_are_rejected(self):
        with self.assertRaises(ModelError):
            triangle_dkt_bending_stiffness(((0,0),(1,0),(2,0)),**self.kw)
        with self.assertRaises(ModelError):
            triangle_dkt_bending_response(self.coords,(0.0,)*8,**self.kw)
        with self.assertRaises(ModelError):
            triangle_dkt_bending_response(self.coords,(0.0,)*9,**self.kw,natural_coordinates=(2,2))


    def test_uniform_pressure_load_conserves_resultant(self):
        from structpin.fem.plate_dkt import triangle_dkt_uniform_pressure_load
        load=triangle_dkt_uniform_pressure_load(self.coords,12.0)
        self.assertEqual(len(load),9)
        self.assertAlmostEqual(sum(load[0::3]),12.0*1.0,places=12)
        self.assertEqual(load[1::3],(0.0,0.0,0.0))
        self.assertEqual(load[2::3],(0.0,0.0,0.0))

    def test_pressure_load_rejects_degenerate_geometry_and_overflow(self):
        from structpin.fem.plate_dkt import triangle_dkt_uniform_pressure_load
        with self.assertRaises(ModelError):
            triangle_dkt_uniform_pressure_load(((0,0),(1,0),(2,0)),1.0)
        with self.assertRaises(ModelError):
            triangle_dkt_uniform_pressure_load(self.coords,float("inf"))


    def test_solver_assembles_uniform_element_pressure(self):
        from structpin.fem.plate_dkt import solve_triangle_dkt_mesh
        result=solve_triangle_dkt_mesh(
            {1:(0,0),2:(2,0),3:(0,1)},((1,2,3),),**self.kw,
            nodal_loads={},element_pressures={0:6.0},
            restraints={1:(True,True,True),2:(True,False,False),3:(True,False,False)}
        )
        self.assertAlmostEqual(sum(result["reactions"][n][0] for n in (1,2,3)),-6.0,places=8)


if __name__=="__main__":
    unittest.main()
