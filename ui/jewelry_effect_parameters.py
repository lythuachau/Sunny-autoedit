from __future__ import annotations

import customtkinter as ctk

from core.jewelry.effect_parameters import parameter_fingerprint, parameter_options

from . import jewelry_widgets as w


class EffectParametersUI:
    def init_effect_parameters(self, settings):
        self.effect_parameters_configured = settings.parameter_overrides is not None
        self.effect_parameter_bindings = (
            dict(settings.parameter_schema_bindings)
            if settings.parameter_schema_bindings is not None
            else None
        )
        self.effect_parameter_values = {}
        self.active_effect_parameter = ""
        for resource_id, values in (settings.parameter_overrides or {}).items():
            self.effect_parameter_values[resource_id] = {
                name: self.effect_parameter_variable(value)
                for name, value in values.items()
            }

    def effect_parameter_variable(self, value):
        variable = ctk.StringVar(value=str(value))
        variable.trace_add("write", lambda *_: self.effect_parameter_changed())
        return variable

    def effect_parameter_changed(self):
        self.effect_parameters_configured = True
        self.creative_changed()

    def gather_effect_parameters(self):
        if not self.effect_parameters_configured:
            return None
        return {
            resource_id: {
                name: float(value.get().replace(",", "."))
                for name, value in values.items()
            }
            for resource_id, values in self.effect_parameter_values.items()
        }

    def render_effect_parameters(self, parent):
        options = parameter_options()
        selected = sorted(self.effect_ids & options.keys())
        panel = ctk.CTkFrame(parent, fg_color=w.SIDE)
        panel.pack(fill="x", padx=18, pady=10)
        w.label(panel, "Tinh chỉnh từng hiệu ứng", bold=True).pack(
            anchor="w", padx=12, pady=10
        )
        if not selected:
            w.note(
                panel,
                "Các mục đã tick chưa có bộ giới hạn tham số đối chiếu. Giữ thông số gốc; không đoán cường độ.",
            ).pack(fill="x", padx=12, pady=10)
            return
        if self.active_effect_parameter not in selected:
            self.active_effect_parameter = selected[0]
        labels = {f"{options[rid]['title']} · {rid}": rid for rid in selected}

        def choose(label):
            self.active_effect_parameter = labels[label]
            self.render()

        picker = ctk.CTkOptionMenu(
            panel,
            values=list(labels),
            command=choose,
            width=360,
            fg_color=w.RAISED,
            button_color=w.JADE_DARK,
        )
        picker.set(
            next(
                label
                for label, rid in labels.items()
                if rid == self.active_effect_parameter
            )
        )
        picker.pack(anchor="w", padx=12, pady=8)
        rid = self.active_effect_parameter
        values = self.effect_parameter_values.get(rid)
        if values is None:
            w.button(
                panel,
                "Tùy chỉnh hiệu ứng này",
                lambda: self.enable_effect_parameters(rid),
                width=220,
            ).pack(anchor="w", padx=12, pady=10)
        else:
            for parameter in options[rid]["parameters"]:
                row = ctk.CTkFrame(panel, fg_color="transparent")
                row.pack(fill="x", padx=12, pady=4)
                w.label(
                    row,
                    f"{parameter['label']} · {parameter['minimum']:g}–{parameter['maximum']:g}",
                    color=w.MUTED,
                ).pack(side="left")
                variable = values.get(parameter["name"])
                if variable is None:
                    variable = ctk.StringVar(value=str(parameter["default"]))
                    variable.trace_add(
                        "write",
                        lambda *_, r=rid, name=parameter["name"], v=variable: (
                            self.edit_default_effect_parameter(r, name, v)
                        ),
                    )
                w.entry(row, variable, width=100).pack(side="right")
            w.button(
                panel,
                "Dùng lại thông số gốc",
                lambda: self.reset_effect_parameters(rid),
                width=220,
            ).pack(anchor="w", padx=12, pady=10)
        w.note(
            panel,
            "Đơn vị theo metadata gói, không phải phần trăm. Có đối chiếu số chưa thay cho kiểm tra hình ảnh thật.",
        ).pack(fill="x", padx=12, pady=10)

    def edit_default_effect_parameter(self, resource_id, name, variable):
        self.effect_parameter_values[resource_id][name] = variable
        self.effect_parameter_changed()

    def enable_effect_parameters(self, resource_id):
        if self.effect_parameter_bindings is None:
            self.effect_parameter_bindings = {}
        self.effect_parameter_bindings[resource_id] = parameter_fingerprint(resource_id)
        self.effect_parameter_values[resource_id] = {
            parameter["name"]: self.effect_parameter_variable(parameter["default"])
            for parameter in parameter_options()[resource_id]["parameters"]
        }
        self.effect_parameter_changed()
        self.render()

    def reset_effect_parameters(self, resource_id):
        self.effect_parameter_values.pop(resource_id, None)
        if self.effect_parameter_bindings is not None:
            self.effect_parameter_bindings.pop(resource_id, None)
        self.effect_parameter_changed()
        self.render()
