"""multi wallet transfers integrated budget ai actions

Revision ID: 2fef9670f8fb
Revises: 262db08d0b87
Create Date: 2026-12-20 20:46:46.395932

Thay đổi:
- Bảng wallets (multi-wallet), transfers (chuyển ví), ai_actions (xác nhận thao tác AI).
- transactions: thêm wallet_id, status (posted|void), index theo ví.
- budgets: thêm period_type, start_date, end_date; bỏ unique constraint cũ (chặn trùng giờ ở service
  để hỗ trợ cả ngân sách tùy chỉnh theo kỳ).
- Di trú dữ liệu: mỗi user hiện có được tạo ví "Tiền mặt" mặc định; giao dịch cũ được gán vào ví này
  để không mất dữ liệu.
"""
from __future__ import annotations

import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '2fef9670f8fb'
down_revision: Union[str, None] = '262db08d0b87'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Bảng wallets ---
    op.create_table(
        'wallets',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('wallet_type', sa.String(length=20), nullable=False),
        sa.Column('initial_balance', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('wallets', schema=None) as batch_op:
        batch_op.create_index('ix_wallets_user_active', ['user_id', 'is_active'], unique=False)
        batch_op.create_index(batch_op.f('ix_wallets_user_id'), ['user_id'], unique=False)

    # --- Bảng ai_actions ---
    op.create_table(
        'ai_actions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('conversation_id', sa.String(length=36), nullable=False),
        sa.Column('action_type', sa.String(length=50), nullable=False),
        sa.Column('payload_json', sa.Text(), nullable=False),
        sa.Column('preview', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('result_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['chatbot_conversations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('ai_actions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_ai_actions_conversation_id'), ['conversation_id'], unique=False)
        batch_op.create_index('ix_ai_actions_user_conversation', ['user_id', 'conversation_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_actions_user_id'), ['user_id'], unique=False)
        batch_op.create_index('ix_ai_actions_user_status', ['user_id', 'status'], unique=False)

    # --- Bảng transfers ---
    op.create_table(
        'transfers',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('source_wallet_id', sa.String(length=36), nullable=False),
        sa.Column('destination_wallet_id', sa.String(length=36), nullable=False),
        sa.Column('amount', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('transfer_date', sa.Date(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['destination_wallet_id'], ['wallets.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['source_wallet_id'], ['wallets.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('transfers', schema=None) as batch_op:
        batch_op.create_index('ix_transfers_destination_wallet', ['destination_wallet_id'], unique=False)
        batch_op.create_index('ix_transfers_source_wallet', ['source_wallet_id'], unique=False)
        batch_op.create_index('ix_transfers_user_date', ['user_id', 'transfer_date'], unique=False)
        batch_op.create_index(batch_op.f('ix_transfers_user_id'), ['user_id'], unique=False)

    # --- budgets: thêm trường kỳ; giữ dữ liệu cũ (period_type mặc định monthly) ---
    with op.batch_alter_table('budgets', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('period_type', sa.String(length=20), nullable=False, server_default='monthly')
        )
        batch_op.add_column(sa.Column('start_date', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('end_date', sa.Date(), nullable=True))
        batch_op.drop_constraint('uq_budgets_user_category_month', type_='unique')

    # --- transactions: thêm wallet_id, status ---
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('wallet_id', sa.String(length=36), nullable=True))
        batch_op.add_column(
            sa.Column('status', sa.String(length=20), nullable=False, server_default='posted')
        )
        batch_op.create_index('ix_transactions_user_wallet', ['user_id', 'wallet_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_transactions_wallet_id'), ['wallet_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_transactions_wallet_id', 'wallets', ['wallet_id'], ['id'], ondelete='SET NULL'
        )

    # --- Di trú dữ liệu: tạo ví mặc định cho user hiện có + gán giao dịch cũ ---
    conn = op.get_bind()
    users = conn.execute(sa.text('SELECT id FROM users')).fetchall()
    for (user_id,) in users:
        existing = conn.execute(
            sa.text('SELECT id FROM wallets WHERE user_id = :uid ORDER BY created_at ASC LIMIT 1'),
            {'uid': user_id},
        ).fetchone()
        if existing is None:
            wallet_id = str(uuid.uuid4())
            conn.execute(
                sa.text(
                    "INSERT INTO wallets (id, user_id, name, wallet_type, initial_balance, is_active, created_at, updated_at) "
                    "VALUES (:id, :uid, 'Tiền mặt', 'cash', 0, :active, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {'id': wallet_id, 'uid': user_id, 'active': True},
            )
        else:
            wallet_id = existing[0]
        conn.execute(
            sa.text('UPDATE transactions SET wallet_id = :wid WHERE user_id = :uid AND wallet_id IS NULL'),
            {'wid': wallet_id, 'uid': user_id},
        )


def downgrade() -> None:
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_transactions_wallet_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_transactions_wallet_id'))
        batch_op.drop_index('ix_transactions_user_wallet')
        batch_op.drop_column('status')
        batch_op.drop_column('wallet_id')

    with op.batch_alter_table('budgets', schema=None) as batch_op:
        batch_op.create_unique_constraint(
            'uq_budgets_user_category_month', ['user_id', 'category_id', 'month']
        )
        batch_op.drop_column('end_date')
        batch_op.drop_column('start_date')
        batch_op.drop_column('period_type')

    with op.batch_alter_table('transfers', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_transfers_user_id'))
        batch_op.drop_index('ix_transfers_user_date')
        batch_op.drop_index('ix_transfers_source_wallet')
        batch_op.drop_index('ix_transfers_destination_wallet')

    op.drop_table('transfers')
    with op.batch_alter_table('ai_actions', schema=None) as batch_op:
        batch_op.drop_index('ix_ai_actions_user_status')
        batch_op.drop_index(batch_op.f('ix_ai_actions_user_id'))
        batch_op.drop_index('ix_ai_actions_user_conversation')
        batch_op.drop_index(batch_op.f('ix_ai_actions_conversation_id'))

    op.drop_table('ai_actions')
    with op.batch_alter_table('wallets', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_wallets_user_id'))
        batch_op.drop_index('ix_wallets_user_active')

    op.drop_table('wallets')
