"""Regression tests for the three-node CST membrane element."""
import math
import unittest

from structpin.fem.shell_membrane import triangle_membrane_response, triangle_membrane_stiffness, triangle_membrane_stiffness_3d
from structpin.model.structural_model import ModelError


class TriangleMembraneTest(unittest.TestCase):
    def setUp(self):
        self.coords = ((0.0, 0.0), (2.0, 0.0), (0.0, 1.0))
        self.kw = dict(elastic_modulus=200.0e9, poisson_ratio=0.25, thickness=0.2)

    def test_stiffness_is_symmetric_and_finite(self):
        k = triangle_membrane_stiffness(self.coords, **self.kw)
        self.assertEqual((len(k), len(k[0])), (6, 6))
        for i in range(6):
            for j in range(6):
                self.assertTrue(math.isfinite(k[i][j]))
                self.assertAlmostEqual(k[i][j], k[j][i], places=7)

    def test_reversing_node_order_preserves_physical_stiffness(self):
        k1 = triangle_membrane_stiffness(self.coords, **self.kw)
        k2 = triangle_membrane_stiffness((self.coords[0], self.coords[2], self.coords[1]), **self.kw)
        # Reversal swaps nodes 2 and 3, so compare after the same DOF permutation.
        permutation = (0, 1, 4, 5, 2, 3)
        for i in range(6):
            for j in range(6):
                self.assertAlmostEqual(k1[i][j], k2[permutation[i]][permutation[j]], places=6)

    def test_three_rigid_body_modes_have_zero_strain_energy(self):
        k = triangle_membrane_stiffness(self.coords, **self.kw)
        modes = (
            (1, 0, 1, 0, 1, 0),
            (0, 1, 0, 1, 0, 1),
            (0, 0, 0, 2, -1, 0),
        )
        for u in modes:
            ku = [sum(k[i][j] * u[j] for j in range(6)) for i in range(6)]
            self.assertLess(max(abs(v) for v in ku), 1e-12*max(abs(value) for row in k for value in row))

    def test_uniform_extension_matches_closed_form_energy(self):
        k = triangle_membrane_stiffness(self.coords, **self.kw)
        # u = epsilon*x, v = 0 gives constant eps_x and zero shear.
        epsilon = 1.0e-5
        u = tuple(v for x, _ in self.coords for v in (epsilon * x, 0.0))
        energy = 0.5 * sum(u[i] * sum(k[i][j] * u[j] for j in range(6)) for i in range(6))
        area = 1.0
        expected = 0.5 * self.kw["elastic_modulus"] / (1.0-self.kw["poisson_ratio"]**2) * self.kw["thickness"] * area * epsilon**2
        self.assertAlmostEqual(energy / expected, 1.0, places=12)

    def test_invalid_and_degenerate_inputs_are_rejected(self):
        bad = [
            (((0, 0), (1, 0), (2, 0)), self.kw),
            (((0, 0), (1, 0)), self.kw),
            (((0, 0), (1, 0), (0, 1)), dict(self.kw, thickness=0)),
            (((0, 0), (1, 0), (0, 1)), dict(self.kw, poisson_ratio=1.0)),
            (((0, 0), (1, 0), (0, 1)), dict(self.kw, elastic_modulus=float("inf"))),
        ]
        for coords, kwargs in bad:
            with self.subTest(coords=coords, kwargs=kwargs):
                with self.assertRaises(ModelError):
                    triangle_membrane_stiffness(coords, **kwargs)


    def test_affine_displacement_recovers_constant_plane_stress(self):
        eps_x, eps_y, gamma_xy = 1.2e-4, -0.4e-4, 0.7e-4
        flat = tuple(value for x, y in self.coords for value in
                     (eps_x*x + 0.5*gamma_xy*y, eps_y*y + 0.5*gamma_xy*x))
        strain, stress, resultants = triangle_membrane_response(self.coords, flat, **self.kw)
        self.assertAlmostEqual(strain[0], eps_x, places=14)
        self.assertAlmostEqual(strain[1], eps_y, places=14)
        self.assertAlmostEqual(strain[2], gamma_xy, places=14)
        E, nu, t = self.kw["elastic_modulus"], self.kw["poisson_ratio"], self.kw["thickness"]
        factor = E / (1.0 - nu*nu)
        expected = (factor*(eps_x + nu*eps_y), factor*(nu*eps_x + eps_y),
                    factor*(1.0-nu)*gamma_xy/2.0)
        for actual, reference in zip(stress, expected):
            self.assertAlmostEqual(actual/reference, 1.0, places=12)
        for actual, reference in zip(resultants, expected):
            self.assertAlmostEqual(actual/(reference*t), 1.0, places=12)

    def test_response_rejects_bad_displacement_vector(self):
        bad = ((0.0,)*5, (0.0,)*7, (0.0, 0.0, 0.0, 0.0, 0.0, float("nan")))
        for values in bad:
            with self.subTest(values=values):
                with self.assertRaises(ModelError):
                    triangle_membrane_response(self.coords, values, **self.kw)

    def test_3d_membrane_stiffness_has_three_translation_dofs_per_node(self):
        from structpin.fem.shell_membrane import triangle_membrane_stiffness_3d
        coords = ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, 1.0, 0.0))
        k = triangle_membrane_stiffness_3d(coords, **self.kw)
        self.assertEqual((len(k), len(k[0])), (9, 9))
        for i in range(9):
            for j in range(9):
                self.assertTrue(math.isfinite(k[i][j]))
                self.assertAlmostEqual(k[i][j], k[j][i], places=6)
        # Uniform rigid translation in any global direction has zero energy.
        for axis in range(3):
            u = tuple(1.0 if i % 3 == axis else 0.0 for i in range(9))
            ku = [sum(k[i][j]*u[j] for j in range(9)) for i in range(9)]
            self.assertLess(max(abs(value) for value in ku), 1e-5)

    def test_3d_membrane_stiffness_is_invariant_under_rigid_rotation(self):
        from structpin.fem.shell_membrane import triangle_membrane_stiffness_3d
        coords = ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, 1.0, 0.0))
        c, s = math.cos(0.61), math.sin(0.61)
        rotate = lambda p: (c*p[0]-s*p[2], p[1], s*p[0]+c*p[2])
        k0 = triangle_membrane_stiffness_3d(coords, **self.kw)
        k1 = triangle_membrane_stiffness_3d(tuple(rotate(p) for p in coords), **self.kw)
        # Compare strain energy after rotating the same nodal displacement field.
        u = (1e-4, 2e-5, -3e-5, 2e-4, -1e-5, 4e-5, -2e-5, 3e-5, 1e-4)
        u_rot = tuple(value for i in range(3) for value in rotate(u[3*i:3*i+3]))
        e0 = sum(u[i]*k0[i][j]*u[j] for i in range(9) for j in range(9))
        e1 = sum(u_rot[i]*k1[i][j]*u_rot[j] for i in range(9) for j in range(9))
        self.assertAlmostEqual(e1/e0, 1.0, places=10)



    def test_3d_mesh_assembly_accumulates_shared_node_contributions(self):
        from structpin.fem.shell_membrane import assemble_triangle_membrane_3d
        nodes = {10: (0.0, 0.0, 0.0), 20: (1.0, 0.0, 0.0),
                 30: (1.0, 1.0, 0.0), 40: (0.0, 1.0, 0.0)}
        ids, rows = assemble_triangle_membrane_3d(
            nodes, ((10, 20, 30), (10, 30, 40)), **self.kw
        )
        self.assertEqual(ids, (10, 20, 30, 40))
        self.assertEqual(len(rows), 12)
        global_scale = max(abs(value) for row in rows for value in row.values())
        symmetry_tolerance = 1e-12 * max(1.0, global_scale)
        for i, row in enumerate(rows):
            for j, value in row.items():
                self.assertLessEqual(abs(value-rows[j].get(i, 0.0)), symmetry_tolerance)
        # A global translation is a zero-energy mode for the assembled membrane.
        for axis in range(3):
            u = [1.0 if i % 3 == axis else 0.0 for i in range(12)]
            ku = [sum(value*u[j] for j, value in row.items()) for row in rows]
            self.assertLess(max(abs(value) for value in ku), 1e-5)

    def test_3d_mesh_assembly_rejects_bad_connectivity(self):
        from structpin.fem.shell_membrane import assemble_triangle_membrane_3d
        nodes = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0)}
        for elements in (((1, 2),), ((1, 1, 3),), ((1, 2, 99),), ()):
            with self.subTest(elements=elements):
                with self.assertRaises(ModelError):
                    assemble_triangle_membrane_3d(nodes, elements, **self.kw)



    def test_constant_edge_line_load_has_exact_resultant(self):
        from structpin.fem.shell_membrane import assemble_triangle_membrane_edge_loads
        nodes = {1: (0.0, 0.0, 0.0), 2: (2.0, 0.0, 0.0), 3: (0.0, 1.0, 0.0)}
        ids, load = assemble_triangle_membrane_edge_loads(nodes, ((1, 2, (5.0, -3.0, 2.0)),))
        self.assertEqual(ids, (1, 2, 3))
        resultant = tuple(sum(load[3*i+k] for i in range(3)) for k in range(3))
        self.assertEqual(resultant, (10.0, -6.0, 4.0))
        self.assertEqual(load[0:3], [5.0, -3.0, 2.0])
        self.assertEqual(load[3:6], [5.0, -3.0, 2.0])

    def test_edge_load_rejects_missing_node_and_nonfinite_traction(self):
        from structpin.fem.shell_membrane import assemble_triangle_membrane_edge_loads
        nodes = {1: (0.0, 0.0, 0.0), 2: (1.0, 0.0, 0.0)}
        for loads in (((1, 9, (1, 0, 0)),), ((1, 2, (1, float("nan"), 0)),)):
            with self.subTest(loads=loads):
                with self.assertRaises(ModelError):
                    assemble_triangle_membrane_edge_loads(nodes, loads)


    def test_constant_surface_pressure_conserves_oriented_resultant(self):
        from structpin.fem.shell_membrane import assemble_triangle_surface_pressure_loads
        nodes = {1: (0.0, 0.0, 0.0), 2: (2.0, 0.0, 0.0), 3: (0.0, 1.0, 0.0)}
        ids, load = assemble_triangle_surface_pressure_loads(nodes, ((1, 2, 3, 6.0),))
        self.assertEqual(ids, (1, 2, 3))
        resultant = tuple(sum(load[3*i+k] for i in range(3)) for k in range(3))
        self.assertEqual(resultant, (0.0, 0.0, 6.0))
        for i in range(3):
            self.assertEqual(load[3*i:3*i+3], (0.0, 0.0, 2.0))

    def test_surface_pressure_reverses_with_element_orientation(self):
        from structpin.fem.shell_membrane import assemble_triangle_surface_pressure_loads
        nodes = {1: (0.0, 0.0, 0.0), 2: (2.0, 0.0, 0.0), 3: (0.0, 1.0, 0.0)}
        _, forward = assemble_triangle_surface_pressure_loads(nodes, ((1, 2, 3, 4.0),))
        _, reverse = assemble_triangle_surface_pressure_loads(nodes, ((1, 3, 2, 4.0),))
        for a, b in zip(forward, reverse):
            self.assertAlmostEqual(a, -b, places=12)

    def test_surface_pressure_rejects_bad_elements(self):
        from structpin.fem.shell_membrane import assemble_triangle_surface_pressure_loads
        nodes = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0)}
        for elements in (((1, 2, 9, 1.0),), ((1, 1, 3, 1.0),),
                         ((1, 2, 3, float("nan")),), ((1, 2, 3, 1.0),)):
            with self.subTest(elements=elements):
                if elements == ((1, 2, 3, 1.0),):
                    degenerate_nodes = {1: (0, 0, 0), 2: (1, 0, 0), 3: (2, 0, 0)}
                    with self.assertRaises(ModelError):
                        assemble_triangle_surface_pressure_loads(degenerate_nodes, elements)
                else:
                    with self.assertRaises(ModelError):
                        assemble_triangle_surface_pressure_loads(nodes, elements)


    def test_surface_pressure_avoids_intermediate_overflow_in_normalization(self):
        from structpin.fem.shell_membrane import assemble_triangle_surface_pressure_loads
        nodes = {1: (0.0, 0.0, 0.0), 2: (1.0e100, 0.0, 0.0),
                 3: (0.0, 1.0e100, 0.0)}
        _, load = assemble_triangle_surface_pressure_loads(nodes, ((1, 2, 3, 1.0e100),))
        self.assertTrue(all(math.isfinite(value) for value in load))
        self.assertAlmostEqual(sum(load[2::3]) / 5.0e299, 1.0, places=12)


    def test_2d_mesh_assembly_accumulates_shared_node_contributions(self):
        from structpin.fem.shell_membrane import assemble_triangle_membrane_2d
        nodes = {10: (0.0, 0.0), 20: (1.0, 0.0),
                 30: (1.0, 1.0), 40: (0.0, 1.0)}
        ids, rows = assemble_triangle_membrane_2d(
            nodes, ((10, 20, 30), (10, 30, 40)), **self.kw
        )
        self.assertEqual(ids, (10, 20, 30, 40))
        self.assertEqual(len(rows), 8)
        for i, row in enumerate(rows):
            for j, value in row.items():
                self.assertAlmostEqual(value, rows[j].get(i, 0.0), places=6)
        for axis in range(2):
            u = [1.0 if i % 2 == axis else 0.0 for i in range(8)]
            ku = [sum(value * u[j] for j, value in row.items()) for row in rows]
            self.assertLess(max(abs(value) for value in ku), 1e-5)

    def test_2d_mesh_assembly_rejects_bad_connectivity(self):
        from structpin.fem.shell_membrane import assemble_triangle_membrane_2d
        nodes = {1: (0, 0), 2: (1, 0), 3: (0, 1)}
        for elements in (((1, 2),), ((1, 1, 3),), ((1, 2, 99),), ()):
            with self.subTest(elements=elements):
                with self.assertRaises(ModelError):
                    assemble_triangle_membrane_2d(nodes, elements, **self.kw)


    def test_2d_mesh_solver_recovers_affine_displacement_and_equilibrium(self):
        from structpin.fem.shell_membrane import (
            assemble_triangle_membrane_2d, solve_triangle_membrane_2d,
        )
        nodes = {1: (0.0, 0.0), 2: (2.0, 0.0), 3: (0.0, 1.0)}
        elements = ((1, 2, 3),)
        ids, rows = assemble_triangle_membrane_2d(nodes, elements, **self.kw)
        target = (0.0, 0.0, 2.0e-4, 0.0, 0.0, -1.0e-4)
        internal = [sum(value * target[j] for j, value in row.items()) for row in rows]
        result = solve_triangle_membrane_2d(
            nodes, elements, **self.kw,
            nodal_loads={1: (0.0, 0.0), 2: (internal[2], 0.0),
                         3: (internal[4], internal[5])},
            restraints={1: (True, True), 2: (False, True)},
        )
        self.assertEqual(result["node_ids"], ids)
        recovered = tuple(
            value for node_id in ids for value in result["displacements"][node_id]
        )
        for actual, expected in zip(recovered, target):
            self.assertAlmostEqual(actual, expected, delta=1e-12)
        for dof in (0, 1, 3):
            self.assertAlmostEqual(result["reactions"][ids[dof // 2]][dof % 2],
                                   internal[dof] - (0.0 if dof in (0, 1, 3) else internal[dof]),
                                   delta=1e-5)
        self.assertEqual(len(result["element_results"]), 1)
        self.assertAlmostEqual(result["element_results"][0]["strain"][0], 1.0e-4, places=12)
        self.assertAlmostEqual(result["element_results"][0]["strain"][1], -1.0e-4, places=12)

    def test_2d_mesh_solver_rejects_unrestrained_and_invalid_supports(self):
        from structpin.fem.shell_membrane import solve_triangle_membrane_2d
        nodes = {1: (0, 0), 2: (1, 0), 3: (0, 1)}
        elements = ((1, 2, 3),)
        with self.assertRaises(ModelError):
            solve_triangle_membrane_2d(
                nodes, elements, **self.kw, nodal_loads={},
                restraints={}
            )
        with self.assertRaises(ModelError):
            solve_triangle_membrane_2d(
                nodes, elements, **self.kw, nodal_loads={},
                restraints={1: (1, False)}
            )


    def test_2d_mesh_solver_accepts_one_shot_element_iterables(self):
        from structpin.fem.shell_membrane import (
            assemble_triangle_membrane_2d, solve_triangle_membrane_2d,
        )
        nodes = {1: (0.0, 0.0), 2: (1.0, 0.0), 3: (0.0, 1.0)}
        elements = ((1, 2, 3),)
        _, rows = assemble_triangle_membrane_2d(nodes, elements, **self.kw)
        target = (0.0, 0.0, 1.0e-4, 0.0, 0.0, 2.0e-4)
        force = [sum(value * target[j] for j, value in row.items()) for row in rows]
        result = solve_triangle_membrane_2d(
            nodes, iter(elements), **self.kw,
            nodal_loads={2: (force[2], 0.0), 3: (force[4], force[5])},
            restraints={1: (True, True), 2: (False, True)},
        )
        self.assertAlmostEqual(result["displacements"][2][0], target[2], delta=1e-12)
        self.assertAlmostEqual(result["displacements"][3][1], target[5], delta=1e-12)


if __name__ == "__main__":
    unittest.main()
