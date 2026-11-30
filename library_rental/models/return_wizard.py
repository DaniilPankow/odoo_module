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
    total_fine_preview = fields.Float(
        string="Попередня сума штрафів",
        compute="_compute_total_fine_preview",
    )

    @api.depends("line_ids.fine_preview")
    def _compute_total_fine_preview(self):
        for wizard in self:
            wizard.total_fine_preview = sum(
                wizard.line_ids.mapped("fine_preview")
            )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids", [])
        loans = self.env["library.loan"]

        if active_model == "library.loan" and active_ids:
            loans = loans.browse(active_ids).exists().filtered(
                lambda loan: loan.state == "active"
            )
        elif active_model == "library.member":
            member = self.env["library.member"].browse(
                self.env.context.get("active_id")
            ).exists()
            loans = member.loan_ids.filtered(lambda loan: loan.state == "active")
        else:
            loan_id = (
                self.env.context.get("default_loan_id")
                or (
                    self.env.context.get("active_id")
                    if active_model == "library.loan"
                    else False
                )
            )
            if loan_id:
                loans = loans.browse(loan_id).exists().filtered(
                    lambda loan: loan.state == "active"
                )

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
        active_lines = self.line_ids.filtered(
            lambda line: line.loan_id and line.loan_id.state == "active"
        )
        if not active_lines:
            raise UserError("Немає активних видач для повернення.")
        skipped_loans = self.line_ids.filtered(
            lambda line: line.loan_id and line.loan_id.state != "active"
        ).mapped("loan_id")
        today = fields.Date.context_today(self)
        loans = active_lines.mapped("loan_id")
        for line in active_lines:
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
                    + (
                        f" Пропущено вже повернені видачі: {len(skipped_loans)}."
                        if skipped_loans
                        else ""
                    )
                ),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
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
        today = fields.Date.context_today(self)
        for line in self:
            line.fine_preview = (
                (today - line.loan_id.due_date).days * fine_rate
                if line.loan_id.due_date and today > line.loan_id.due_date
                else 0.0
            )
