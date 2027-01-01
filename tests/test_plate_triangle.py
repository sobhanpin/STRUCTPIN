"""Tests for coupled flat triangular plate membrane and bending assembly."""
import math
import unittest
from structpin.fem.plate_triangle import triangle_plate_stiffness,assemble_triangle_plate_mesh,solve_triangle_plate_mesh
from structpin.model.structural_model import ModelError
from structpin.fem.linalg import SingularSystemError


class FlatTrianglePlateTest(unittest.TestCase):
    def setUp(self):
        self.nodes={1:(0.0,0.0),2:(2.0,0.0),3:(0.0,1.0)}
        self.elements=((1,2,3),)
        self.kw=dict(elastic_modulus=30e9,poisson_ratio=0.2,thickness=0.15)

    def test_element_is_15_by_15_symmetric_and_finite(self):
        k=triangle_plate_stiffness(tuple(self.nodes[n] for n in (1,2,3)),**self.kw)
        self.assertEqual((len(k),len(k[0])),(15,15))
        for i in range(15):
            for j in range(15):
                self.assertTrue(math.isfinite(k[i][j]))
                self.assertAlmostEqual(k[i][j],k[j][i],delta=1e-8*max(1.0,abs(k[i][j])))

    def test_membrane_and_bending_blocks_are_separated(self):
        k=triangle_plate_stiffness(tuple(self.nodes[n] for n in (1,2,3)),**self.kw)
        for i in range(15):
            for j in range(15):
                if (i%5<2 and j%5>=2) or (i%5>=2 and j%5<2):
                    self.assertEqual(k[i][j],0.0)

    def test_mesh_assembly_and_solve(self):
        ids,rows,e=assemble_triangle_plate_mesh(self.nodes,iter(self.elements),**self.kw)
        self.assertEqual(ids,(1,2,3)); self.assertEqual(len(rows),15)
        result=solve_triangle_plate_mesh(self.nodes,self.elements,**self.kw,
            nodal_loads={2:(1.0,0.0,1.0,0.0,0.0)},
            restraints={1:(True,True,True,True,True),
                        2:(False,True,True,False,False),
                        3:(True,False,True,False,False)})
        self.assertEqual(len(result["element_results"]),1)
        self.assertTrue(all(math.isfinite(v) for v in result["displacements"][2]))

    def test_unstable_plate_is_rejected(self):
        with self.assertRaises(SingularSystemError):
            solve_triangle_plate_mesh(self.nodes,self.elements,**self.kw,nodal_loads={},
                restraints={1:(True,True,True,True,True)})

    def test_bad_loads_and_support_flags_are_rejected(self):
        with self.assertRaises(ModelError):
            solve_triangle_plate_mesh(self.nodes,self.elements,**self.kw,nodal_loads={2:(1,2)},
                restraints={1:(True,True,True,True,True)})
        with self.assertRaises(ModelError):
            solve_triangle_plate_mesh(self.nodes,self.elements,**self.kw,nodal_loads={},
                restraints={1:(1,True,True,True,True)})


if __name__=="__main__":
    unittest.main()
