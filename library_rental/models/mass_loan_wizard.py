from odoo import api, fields, models
from odoo.exceptions import UserError


class LibraryMassLoanWizard(models.TransientModel):
    _name = "library.mass.loan.wizard"
    _description = "Масова видача книг"

    member_id = fields.Many2one("library.member", required=True)
    loan_date = fields.Date(
        default=lambda self: fields.Date.context_today(self),
        required=True,
    )
    line_ids = fields.One2many(
        "library.mass.loan.wizard.line",
        "wizard_id",
        string="Примірники",
    )

    def action_confirm(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError("Додайте щонайменше один примірник.")

        copy_ids = [line.copy_id.id for line in self.line_ids if line.copy_id]
        if len(copy_ids) != len(self.line_ids):
            raise UserError("Кожен рядок має містити примірник.")
        if len(copy_ids) != len(set(copy_ids)):
            raise UserError("Один примірник не можна додати кілька разів.")

        copies = self.env["library.copy"].browse(copy_ids)
        unavailable_copies = copies.filtered(lambda copy: not copy.is_available)
        if unavailable_copies:
            names = ", ".join(unavailable_copies.mapped("display_name"))
            raise UserError(
                f"Ці примірники вже зайняті: {names}"
            )

        loan_date = self.loan_date or fields.Date.context_today(self)
        loans = self.env["library.loan"].create([
            {
                "copy_id": copy.id,
                "member_id": self.member_id.id,
                "loan_date": loan_date,
                "state": "active",
            }
            for copy in copies
        ])
        return {
            "type": "ir.actions.act_window",
            "name": "Створені видачі",
            "res_model": "library.loan",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", loans.ids)],
            "target": "current",
        }


class LibraryMassLoanWizardLine(models.TransientModel):
    _name = "library.mass.loan.wizard.line"
    _description = "Рядок масової видачі"

    wizard_id = fields.Many2one(
        "library.mass.loan.wizard",
        required=True,
        ondelete="cascade",
    )
    copy_id = fields.Many2one(
        "library.copy",
        required=True,
        domain=[("is_available", "=", True)],
    )
    book_id = fields.Many2one(
        related="copy_id.book_id",
        readonly=True,
    )
    author = fields.Char(
        related="copy_id.book_id.author",
        readonly=True,
    )
    publish_year = fields.Char(
        related="copy_id.publish_year",
        readonly=True,
    )
    condition = fields.Selection(
        related="copy_id.condition",
        readonly=True,
    )
