from odoo import fields, models
from odoo.exceptions import UserError


class LibraryMassLoanWizard(models.TransientModel):
    _name = "library.mass.loan.wizard"
    _description = "Масова видача книг"

    member_id = fields.Many2one("library.member", required=True)
    loan_date = fields.Date(default=fields.Date.context_today, required=True)
    copy_ids = fields.Many2many(
        "library.copy",
        required=True,
        domain=[("is_available", "=", True)],
    )

    def action_confirm(self):
        self.ensure_one()
        unavailable_copies = self.copy_ids.filtered(lambda copy: not copy.is_available)
        if unavailable_copies:
            names = ", ".join(unavailable_copies.mapped("display_name"))
            raise UserError(
                f"Ці примірники вже зайняті й не можуть бути видані: {names}"
            )

        loans = self.env["library.loan"].create([
            {
                "copy_id": copy.id,
                "member_id": self.member_id.id,
                "loan_date": self.loan_date,
                "state": "active",
            }
            for copy in self.copy_ids
        ])
        return {
            "type": "ir.actions.act_window",
            "name": "Створені видачі",
            "res_model": "library.loan",
            "view_mode": "list,form",
            "domain": [("id", "in", loans.ids)],
            "target": "current",
        }
