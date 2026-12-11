"""Current cutover backfill SQL artifacts."""

from __future__ import annotations


def legacy_graph_validation_sql() -> str:
    """Return validation used by the current cutover migration entrypoint."""
    return """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM chat_messages child
                LEFT JOIN chat_messages parent ON parent.id = child.parent_chat_message_id
                WHERE child.parent_chat_message_id IS NOT NULL
                  AND parent.id IS NULL
            ) THEN
                RAISE EXCEPTION 'legacy chat graph contains a missing parent';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM chat_sessions session
                WHERE EXISTS (
                    SELECT 1 FROM chat_messages message
                    WHERE message.session_id = session.id
                )
                  AND NOT EXISTS (
                    SELECT 1
                    FROM chat_messages candidate
                    WHERE candidate.session_id = session.id
                      AND NOT EXISTS (
                          SELECT 1
                          FROM chat_messages child
                          WHERE child.parent_chat_message_id = candidate.id
                      )
                )
            ) THEN
                RAISE EXCEPTION 'legacy chat graph contains a session without a leaf';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM chat_messages child
                JOIN chat_messages parent ON parent.id = child.parent_chat_message_id
                WHERE child.session_id <> parent.session_id
            ) THEN
                RAISE EXCEPTION 'legacy chat graph contains a cross-session parent';
            END IF;

            IF EXISTS (
                WITH RECURSIVE ancestry AS (
                    SELECT
                        message.id AS origin_id,
                        message.parent_chat_message_id AS next_id,
                        ARRAY[message.id]::uuid[] AS visited,
                        false AS cyclic
                    FROM chat_messages message
                    UNION ALL
                    SELECT
                        ancestry.origin_id,
                        parent.parent_chat_message_id,
                        ancestry.visited || parent.id,
                        parent.id = ANY(ancestry.visited)
                    FROM ancestry
                    JOIN chat_messages parent ON parent.id = ancestry.next_id
                    WHERE NOT ancestry.cyclic
                )
                SELECT 1 FROM ancestry WHERE cyclic
            ) THEN
                RAISE EXCEPTION 'legacy chat graph contains a cycle';
            END IF;

            IF EXISTS (
                SELECT message.id
                FROM chat_messages message
                GROUP BY message.id
                HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION 'legacy chat graph contains duplicate message identities';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM (
                    VALUES
                        ('chat_sessions', 'created_at'),
                        ('chat_sessions', 'last_activity'),
                        ('chat_messages', 'created_at')
                ) AS required(table_name, column_name)
                LEFT JOIN information_schema.columns column_contract
                  ON column_contract.table_schema = 'public'
                 AND column_contract.table_name = required.table_name
                 AND column_contract.column_name = required.column_name
                WHERE column_contract.data_type IS DISTINCT FROM 'timestamp with time zone'
                   OR column_contract.is_nullable IS DISTINCT FROM 'NO'
            ) THEN
                RAISE EXCEPTION 'legacy chat graph contains an invalid UTC timestamp contract';
            END IF;

        END;
        $$;
    """


def settlement_backfill_sql() -> str:
    """Return the current cutover settlement backfill statement."""
    return """
        INSERT INTO chat_session_settlements (
            session_id,
            status,
            settled_revision,
            settlement_generation,
            selection_kind,
            selected_message_id,
            updated_at
        )
        SELECT
            session.id,
            'settled',
            session.revision,
            1,
            CASE WHEN selected.id IS NULL THEN 'empty' ELSE 'selected-leaf' END,
            selected.id,
            now()
        FROM chat_sessions session
        LEFT JOIN LATERAL (
            SELECT candidate.id
            FROM chat_messages candidate
            WHERE candidate.session_id = session.id
              AND NOT EXISTS (
                  SELECT 1
                  FROM chat_messages child
                  WHERE child.parent_chat_message_id = candidate.id
              )
            ORDER BY candidate.created_at DESC, candidate.id DESC
            LIMIT 1
        ) selected ON true
        ON CONFLICT (session_id) DO NOTHING
    """
