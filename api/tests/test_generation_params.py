import unittest

from routers.generation import build_generation_params, require_texture_confidence, require_textured_output


class GenerationParamsTests(unittest.TestCase):
    def test_public_generation_defaults_require_mps_without_cpu_fallback(self) -> None:
        params = build_generation_params(
            remesh=None,
            enable_texture=None,
            texture_resolution=None,
            model_params={},
        )

        self.assertEqual(params["device_preference"], "mps")
        self.assertEqual(params["allow_cpu_fallback"], False)
        self.assertEqual(params["enable_texture"], True)
        self.assertEqual(params["texture_resolution"], 512)
        self.assertEqual(params["require_alpha_texture"], False)
        self.assertEqual(params["geometry_mode"], "reconstruction")
        self.assertEqual(params["complete_shape_fallback"], False)
        self.assertEqual(params["reconstruction_candidate_count"], 3)
        self.assertEqual(params["texture_method"], "mps_uv_bake")
        self.assertEqual(params["validate_source_suitability"], False)

    def test_public_generation_defaults_include_material_fallback_order(self) -> None:
        params = build_generation_params(None, None, None, {})

        self.assertEqual(
            params["material_fallback_order"],
            ["texture", "vertex_color", "material_color"],
        )

    def test_model_params_cannot_override_runtime_keys(self) -> None:
        params = build_generation_params(None, None, None, {
            "device_preference": "cuda",
            "allow_cpu_fallback": True,
            "material_fallback_order": ["none"],
        })

        self.assertEqual(params["device_preference"], "mps")
        self.assertEqual(params["allow_cpu_fallback"], False)
        self.assertEqual(params["material_fallback_order"], ["texture", "vertex_color", "material_color"])

    def test_invalid_model_params_still_produce_defaults(self) -> None:
        params = build_generation_params(None, None, None, None)

        self.assertEqual(params["device_preference"], "mps")
        self.assertEqual(params["allow_cpu_fallback"], False)

    def test_weight_mutation_request_keys_are_stripped(self) -> None:
        params = build_generation_params(None, None, None, {
            "convert_weights": True,
            "rewrite_model_weights": True,
            "quantize_weights_for_mps": True,
            "prompt_strength": 0.8,
        })

        self.assertNotIn("convert_weights", params)
        self.assertNotIn("rewrite_model_weights", params)
        self.assertNotIn("quantize_weights_for_mps", params)
        self.assertEqual(params["prompt_strength"], 0.8)

    def test_internal_remesh_value_is_preserved(self) -> None:
        params = build_generation_params("triangle", None, None, {})

        self.assertEqual(params["remesh"], "triangle")

    def test_internal_texture_options_are_preserved(self) -> None:
        params = build_generation_params(None, True, 1024, {})

        self.assertEqual(params["enable_texture"], True)
        self.assertEqual(params["texture_resolution"], 1024)

    def test_textured_generation_requires_texture_color_source(self) -> None:
        with self.assertRaises(RuntimeError):
            require_textured_output({"enable_texture": True}, "none")

    def test_non_texture_generation_allows_plain_output(self) -> None:
        require_textured_output({"enable_texture": False}, "none")

    def test_mps_uv_bake_rejects_excessive_fill(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "filled too much"):
            require_texture_confidence(
                {"texture_method": "mps_uv_bake"},
                {"texture_filled_coverage": 0.95},
            )

    def test_internal_json_params_remain_type_compatible(self) -> None:
        params = build_generation_params(None, None, None, {"seed": 123})

        self.assertEqual(params["seed"], 123)

    def test_internal_json_params_can_disable_alpha_requirement(self) -> None:
        params = build_generation_params(None, None, None, {"require_alpha_texture": False})

        self.assertEqual(params["require_alpha_texture"], False)

    def test_public_json_params_cannot_weaken_reconstruction_defaults(self) -> None:
        params = build_generation_params(None, False, None, {
            "geometry_mode": "complete_cutout",
            "reconstruction_candidate_count": 1,
            "require_visual_validation": False,
        })

        self.assertEqual(params["geometry_mode"], "reconstruction")
        self.assertEqual(params["complete_shape_fallback"], False)
        self.assertEqual(params["reconstruction_candidate_count"], 3)
        self.assertEqual(params["require_visual_validation"], True)
        self.assertEqual(params["enable_texture"], True)

    def test_internal_generation_params_can_preserve_legacy_tuning(self) -> None:
        params = build_generation_params(None, False, None, {
            "geometry_mode": "complete_cutout",
            "reconstruction_candidate_count": 1,
            "require_visual_validation": False,
        }, public_generation=False)

        self.assertEqual(params["geometry_mode"], "complete_cutout")
        self.assertEqual(params["complete_shape_fallback"], True)
        self.assertEqual(params["reconstruction_candidate_count"], 1)
        self.assertEqual(params["require_visual_validation"], False)
        self.assertEqual(params["enable_texture"], False)

    def test_reconstruction_mode_uses_model_path(self) -> None:
        params = build_generation_params(None, None, None, {"geometry_mode": "reconstruction"})

        self.assertEqual(params["geometry_mode"], "reconstruction")
        self.assertEqual(params["complete_shape_fallback"], False)
        self.assertEqual(params["validate_source_suitability"], False)

    def test_complete_cutout_mode_can_accept_flat_cropped_inputs(self) -> None:
        params = build_generation_params(None, None, None, {"geometry_mode": "complete_cutout"}, public_generation=False)

        self.assertEqual(params["geometry_mode"], "complete_cutout")
        self.assertEqual(params["complete_shape_fallback"], True)
        self.assertEqual(params["validate_source_suitability"], False)


if __name__ == "__main__":
    unittest.main()
