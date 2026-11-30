import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class LibraryLoan(models.Model):
    _name = "library.loan"
    _description = "Library Loan"
    _rec_name = "name"

    LOAN_PERIOD_DAYS = 14
    FINE_RATE_PER_DAY = 5.0
    EXTENSION_DAYS = 14
    MAX_EXTENSIONS = 2

    name = fields.Char(
        readonly=True,
        copy=False,
    )
    copy_id = fields.Many2one("library.copy", required=True, ondelete="restrict")
    member_id = fields.Many2one("library.member", required=True, ondelete="restrict")
    loan_date = fields.Date(
        default=lambda self: fields.Date.context_today(self),
    )
    extra_days = fields.Integer(
        string="Додаткові дні",
        default=0,
        readonly=True,
        copy=False,
    )
    extension_count = fields.Integer(
        string="Кількість продовжень",
        default=0,
        readonly=True,
        copy=False,
    )
    due_date = fields.Date(
        string="Термін повернення",
        compute="_compute_due_date",
        store=True,
    )
    fine_amount = fields.Float(
        string="Сума штрафу",
        compute="_compute_fine_amount",
        store=True,
    )
    is_overdue = fields.Boolean(
        string="Прострочено",
        compute="_compute_is_overdue",
    )
    return_date = fields.Date()
    state = fields.Selection(
        [
            ("active", "Active"),
            ("returned", "Returned"),
        ],
        default="active",
    )
    book_id = fields.Many2one(
        related="copy_id.book_id",
        store=False,
        readonly=True,
    )
    author = fields.Char(related="copy_id.book_id.author", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == "Нова видача":
                vals["name"] = self.env["ir.sequence"].next_by_code("library.loan")
        return super().create(vals_list)

    @api.depends("name")
    def _compute_display_name(self):
        for record in self:
            record.display_name = (
                record.name if record.id and record.name else "Нова видача"
            )

    @api.depends("loan_date", "extra_days")
    def _compute_due_date(self):
        for record in self:
            record.due_date = (
                record.loan_date
                + timedelta(days=self.LOAN_PERIOD_DAYS + record.extra_days)
                if record.loan_date
                else False
            )

    def action_extend(self, days=None):
        self.ensure_one()
        if self.state != "active":
            raise UserError("Продовжити можна лише активну видачу.")
        if self.extension_count >= self.MAX_EXTENSIONS:
            raise UserError("Досягнуто ліміт продовжень.")

        days = self.EXTENSION_DAYS if days is None else days
        if days <= 0:
            raise UserError("Кількість днів продовження має бути більшою за нуль.")

        old_due_date = self.due_date
        if not old_due_date:
            raise UserError("Неможливо продовжити видачу без терміну повернення.")
        today = fields.Date.context_today(self)
        base_date = max(old_due_date, today)
        new_due_date = base_date + timedelta(days=days)
        added_days = (new_due_date - old_due_date).days
        self.write({
            "extra_days": self.extra_days + added_days,
            "extension_count": self.extension_count + 1,
        })
        _logger.info(
            "Видачу %s продовжено: термін %s → %s",
            self.id,
            old_due_date,
            new_due_date,
        )

    @api.depends("return_date", "due_date")
    def _compute_fine_amount(self):
        for record in self:
            record.fine_amount = (
                (record.return_date - record.due_date).days * self.FINE_RATE_PER_DAY
                if record.return_date and record.due_date and record.return_date > record.due_date
                else 0.0
            )

    @api.depends("state", "due_date")
    def _compute_is_overdue(self):
        for record in self:
            record.is_overdue = bool(
                record.state == "active"
                and record.due_date
                and record.due_date < fields.Date.context_today(record)
            )

    @api.onchange("copy_id")
    def _onchange_copy_id(self):
        if self.copy_id and self.env["library.loan"].search_count([
            ("copy_id", "=", self.copy_id.id),
            ("state", "=", "active"),
            ("id", "!=", self._origin.id),
        ]):
            return {
                "warning": {
                    "title": "Примірник уже видано",
                    "message": f"Для примірника «{self.copy_id.display_name}» уже є активна видача.",
                },
            }

    @api.constrains("copy_id", "state")
    def _check_active_copy_loan(self):
        for rec in self:
            if rec.state == "active" and rec.copy_id:
                other_loans = self.env["library.loan"].search([
                    ("copy_id", "=", rec.copy_id.id),
                    ("state", "=", "active"),
                    ("id", "!=", rec.id),
                ])
                if other_loans:
                    raise ValidationError(
                        f"Примірник «{rec.copy_id.display_name}» уже має активну видачу."
                    )

    @api.constrains("loan_date", "due_date")
    def _check_due_date_after_loan_date(self):
        for rec in self:
            if rec.loan_date and rec.due_date and rec.due_date <= rec.loan_date:
                raise ValidationError(
                    "Термін повернення має бути пізніше дати видачі."
                )

    @api.constrains("loan_date", "return_date")
    def _check_return_date_not_before_loan_date(self):
        for rec in self:
            if rec.loan_date and rec.return_date and rec.return_date < rec.loan_date:
                raise ValidationError(
                    "Дата повернення не може бути раніше дати видачі."
                )

    @api.constrains("state", "return_date")
    def _check_state_return_date(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.state == "active" and rec.return_date:
                raise ValidationError(
                    "Для активної видачі дата повернення має бути порожньою."
                )
            if rec.state == "returned" and not rec.return_date:
                raise ValidationError(
                    "Для поверненої видачі потрібно вказати дату повернення."
                )
            if rec.return_date and rec.return_date > today:
                raise ValidationError(
                    "Дата повернення не може бути пізніше сьогоднішньої дати."
                )

    @api.model
    def _cron_check_overdue_loans(self):
        overdue_loans = self.search([
            ("state", "=", "active"),
            ("due_date", "<", fields.Date.context_today(self)),
        ])
        for loan in overdue_loans:
            try:
                with self.env.cr.savepoint():
                    _logger.info(
                        "Прострочена видача %s, термін повернення: %s",
                        loan.id,
                        loan.due_date,
                    )
            except Exception:
                _logger.exception("Не вдалося обробити видачу %s", loan.id)
                continue
        _logger.info("Загальна кількість прострочених видач: %s", len(overdue_loans))
