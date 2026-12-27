"""append_chat_turn function: save a question, its answer and citations together

Revision ID: 8c1f5d2a7e94
Revises: 4bb548833347
Create Date: 2026-12-27 21:40:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "8c1f5d2a7e94"
down_revision: str | Sequence[str] | None = "4bb548833347"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SIGNATURE = "public.append_chat_turn(uuid, text, uuid, text, jsonb, text)"


def upgrade() -> None:
    # SECURITY INVOKER: runs as the signed-in user, so the RLS policies still decide.
    op.execute(
        """
        CREATE FUNCTION public.append_chat_turn(
            p_thread_id uuid,
            p_question text,
            p_answer_id uuid,
            p_answer text,
            p_citations jsonb,
            p_new_title text
        ) RETURNS void
        LANGUAGE plpgsql
        SECURITY INVOKER
        SET search_path = ''
        AS $$
        DECLARE
            v_sequence integer;
        BEGIN
            -- Locks the thread, so two turns at once can't take the same sequence numbers.
            PERFORM 1 FROM public.chat_threads WHERE id = p_thread_id FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Thread not found' USING ERRCODE = 'no_data_found';
            END IF;

            SELECT coalesce(max(m.sequence) + 1, 0) INTO v_sequence
            FROM public.chat_messages AS m
            WHERE m.thread_id = p_thread_id;

            INSERT INTO public.chat_messages (id, thread_id, role, content, parts, sequence)
            VALUES
                (
                    gen_random_uuid(), p_thread_id, 'user', p_question,
                    jsonb_build_array(jsonb_build_object('type', 'text', 'text', p_question)),
                    v_sequence
                ),
                (
                    p_answer_id, p_thread_id, 'assistant', p_answer,
                    jsonb_build_array(jsonb_build_object('type', 'text', 'text', p_answer)),
                    v_sequence + 1
                );

            INSERT INTO public.message_citations (
                message_id, chunk_id, citation_index, excerpt, ticker,
                company_name, form, filing_date, page, section
            )
            SELECT
                p_answer_id, c.chunk_id, c.citation_index, c.excerpt, c.ticker,
                c.company_name, c.form, c.filing_date, c.page, c.section
            FROM jsonb_to_recordset(p_citations) AS c(
                chunk_id uuid, citation_index integer, excerpt text, ticker text,
                company_name text, form text, filing_date date, page text, section text
            );

            -- Moves the thread to the top of the list; a null title keeps the current one.
            UPDATE public.chat_threads AS t
            SET updated_at = now(), title = coalesce(p_new_title, t.title)
            WHERE t.id = p_thread_id;
        END;
        $$
        """
    )
    # Supabase lets everyone call new functions by default; only signed-in users should.
    op.execute(f"REVOKE EXECUTE ON FUNCTION {SIGNATURE} FROM PUBLIC, anon")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO authenticated")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {SIGNATURE}")
