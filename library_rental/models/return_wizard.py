from odoo import api, fields, models
from odoo.exceptions import UserError


class LibraryReturnWizard(models.TransientModel):
    _name = "library.return.wizard"
    _description = "Майстер повернення книг"

    line_ids = fields.One2many(
        "library.return.wizard.line",
        "wizard_id",
        string="Видачі для повернення",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids", [])
        loans = self.env["library.loan"]

        if active_model == "library.loan" and active_ids:
            loans = loans.browse(active_ids).exists()
        elif active_model == "library.member":
            member = self.env["library.member"].browse(
                self.env.context.get("active_id")
            ).exists()
            loans = member.loan_ids.filtered(lambda loan: loan.state == "active")
        elif active_model == "library.loan" and self.env.context.get("active_id"):
            loans = loans.browse(self.env.context["active_id"]).exists()

        values["line_ids"] = [
            (
                0,
                0,
                {
                    "loan_id": loan.id,
                    "condition_on_return": loan.copy_id.condition,
                },
            )
            for loan in loans
        ]
        return values

    def action_confirm(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError("Додайте хоча б одну видачу для повернення.")

        inactive_loans = self.line_ids.filtered(
            lambda line: line.loan_id.state != "active"
        ).mapped("loan_id")
        if inactive_loans:
            names = ", ".join(inactive_loans.mapped("display_name"))
            raise UserError(
                f"Повернути можна лише активні видачі. Неактивні: {names}"
            )

        today = fields.Date.context_today(self)
        loans = self.line_ids.mapped("loan_id")
        for line in self.line_ids:
            line.loan_id.write({
                "state": "returned",
                "return_date": today,
            })
            line.loan_id.copy_id.condition = line.condition_on_return

        loans.flush_recordset(["fine_amount"])
        total_fine = sum(loans.mapped("fine_amount"))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Повернення оформлено",
                "message": (
                    f"Повернено видач: {len(loans)}. "
                    f"Загальна сума штрафів: {total_fine:.2f} грн."
                ),
                "type": "success",
                "sticky": False,
            },
        }


class LibraryReturnWizardLine(models.TransientModel):
    _name = "library.return.wizard.line"
    _description = "Рядок майстра повернення"

    wizard_id = fields.Many2one(
        "library.return.wizard",
        required=True,
        ondelete="cascade",
    )
    loan_id = fields.Many2one(
        "library.loan",
        required=True,
        ondelete="cascade",
    )
    condition_on_return = fields.Selection(
        selection=lambda self: self.env["library.copy"]._fields[
            "condition"
        ]._description_selection(self.env),
        required=True,
    )
    notes = fields.Text()
    fine_preview = fields.Float(
        string="Попередній штраф",
        compute="_compute_fine_preview",
    )

    @api.depends("loan_id.due_date")
    def _compute_fine_preview(self):
        fine_rate = self.env["library.loan"].FINE_RATE_PER_DAY
        for line in self:
            today = fields.Date.context_today(line)
            line.fine_preview = (
                max((today - line.loan_id.due_date).days, 0) * fine_rate
                if line.loan_id.due_date
                else 0.0
            )
