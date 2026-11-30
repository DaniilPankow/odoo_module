from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class LibraryExtendWizard(models.TransientModel):
    _name = "library.extend.wizard"
    _description = "Продовження терміну видачі"

    loan_id = fields.Many2one(
        "library.loan",
        required=True,
        ondelete="cascade",
    )
    days = fields.Integer(
        default=lambda self: self.env["library.loan"].EXTENSION_DAYS,
        required=True,
    )
    new_due_date = fields.Date(
        compute="_compute_new_due_date",
        readonly=True,
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get("active_model") == "library.loan":
            values["loan_id"] = self.env.context.get("active_id")
        return values

    @api.depends("loan_id.due_date", "days")
    def _compute_new_due_date(self):
        for wizard in self:
            if wizard.loan_id.due_date and wizard.days:
                today = fields.Date.context_today(wizard)
                wizard.new_due_date = max(
                    wizard.loan_id.due_date, today
                ) + timedelta(days=wizard.days)
            else:
                wizard.new_due_date = False

    def action_confirm(self):
        self.ensure_one()
        if self.days <= 0:
            raise UserError("Кількість днів продовження має бути більшою за нуль.")
        self.loan_id.action_extend(self.days)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Видачу продовжено",
                "message": (
                    f"Новий термін повернення: {self.loan_id.due_date}."
                ),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
