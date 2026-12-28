import math
import pytest

from structpin.design.steel.weld_group_out_of_plane import (
    STATUS_MECHANICS_ONLY,
    WeldSegment3D,
    analyze_elastic_weld_group_out_of_plane,
)


def rectangle():
    return (
        WeldSegment3D("bottom", -1.0, -0.5, 1.0, -0.5),
        WeldSegment3D("right", 1.0, -0.5, 1.0, 0.5),
        WeldSegment3D("top", 1.0, 0.5, -1.0, 0.5),
        WeldSegment3D("left", -1.0, 0.5, -1.0, -0.5),
    )


def test_out_of_plane_uniform_axial_force_recovers_equilibrium():
    response = analyze_elastic_weld_group_out_of_plane(
        rectangle(), axial_force_N=12000.0
    )
    assert response.recovered_axial_N == pytest.approx(12000.0)
    assert response.recovered_moment_x_Nm == pytest.approx(0.0, abs=1e-9)
    assert response.recovered_moment_y_Nm == pytest.approx(0.0, abs=1e-9)
    assert response.maximum_endpoint_force_N_per_m == pytest.approx(2000.0)
    assert response.status == STATUS_MECHANICS_ONLY


def test_out_of_plane_biaxial_moments_and_axial_force_recover_exactly():
    response = analyze_elastic_weld_group_out_of_plane(
        rectangle(), axial_force_N=17000.0,
        moment_x_Nm=4300.0, moment_y_Nm=-2800.0,
    )
    assert response.recovered_axial_N == pytest.approx(17000.0)
    assert response.recovered_moment_x_Nm == pytest.approx(4300.0)
    assert response.recovered_moment_y_Nm == pytest.approx(-2800.0)
    assert len(response.endpoint_forces) == 8
    assert all(math.isfinite(row.force_z_N_per_m) for row in response.endpoint_forces)


def test_out_of_plane_asymmetric_group_recovers_equilibrium():
    segments = (
        WeldSegment3D("a", 0.0, 0.0, 1.2, 0.0),
        WeldSegment3D("b", 1.2, 0.0, 1.2, 0.7),
        WeldSegment3D("c", 1.2, 0.7, 0.0, 0.7),
        WeldSegment3D("d", 0.0, 0.7, 0.0, 0.0),
        WeldSegment3D("tail", 0.0, 0.0, -0.4, -0.2),
    )
    response = analyze_elastic_weld_group_out_of_plane(
        segments, axial_force_N=-9000.0,
        moment_x_Nm=2100.0, moment_y_Nm=3700.0,
    )
    assert response.recovered_axial_N == pytest.approx(-9000.0)
    assert response.recovered_moment_x_Nm == pytest.approx(2100.0)
    assert response.recovered_moment_y_Nm == pytest.approx(3700.0)


@pytest.mark.parametrize("scale", [1e-6, 1e6])
def test_out_of_plane_solver_is_stable_across_geometry_scales(scale):
    segments = tuple(
        WeldSegment3D(
            row.segment_id,
            row.x1_m * scale, row.y1_m * scale,
            row.x2_m * scale, row.y2_m * scale,
        )
        for row in rectangle()
    )
    response = analyze_elastic_weld_group_out_of_plane(
        segments, axial_force_N=12000.0,
        moment_x_Nm=4300.0 * scale, moment_y_Nm=-2800.0 * scale,
    )
    assert response.recovered_axial_N == pytest.approx(12000.0)
    assert response.recovered_moment_x_Nm == pytest.approx(4300.0 * scale)
    assert response.recovered_moment_y_Nm == pytest.approx(-2800.0 * scale)


def test_out_of_plane_rejects_collinear_group_for_biaxial_equilibrium():
    with pytest.raises(ValueError, match="پایدار نیست"):
        analyze_elastic_weld_group_out_of_plane(
            (WeldSegment3D("a", 0.0, 0.0, 1.0, 0.0),),
            axial_force_N=1000.0,
        )


def test_out_of_plane_rejects_duplicate_and_zero_length_segments():
    with pytest.raises(ValueError, match="تکراری"):
        analyze_elastic_weld_group_out_of_plane(
            (WeldSegment3D("a", 0.0, 0.0, 1.0, 0.0),
             WeldSegment3D("a", 0.0, 1.0, 1.0, 1.0))
        )
    with pytest.raises(ValueError, match="مثبت"):
        analyze_elastic_weld_group_out_of_plane(
            (WeldSegment3D("a", 0.0, 0.0, 0.0, 0.0),)
        )


def test_out_of_plane_does_not_claim_design_capacity():
    response = analyze_elastic_weld_group_out_of_plane(
        rectangle(), axial_force_N=1000.0
    )
    assert response.status == "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    assert any("ظرفیت طراحی" in item for item in response.limitations)
