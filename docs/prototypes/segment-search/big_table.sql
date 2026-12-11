-- Big table: one row per input (a form submission, or a list-import MQL with no submission).
-- A submission is paired with an MQL of the same contact: the one it triggered, else the contact's closest.
-- Change as_of to replay the data as it looked at a given moment.
WITH
    params AS (
        SELECT TIMESTAMPTZ '2026-10-09 00:00:00+00' AS as_of
    ),
    freemail AS (  -- time of the last MQL created for a free-mail contact
        SELECT MAX(me.mql_timestamp) AS stop_at
        FROM mql_events me
            JOIN contacts c ON c.contact_id = me.contact_id
        WHERE LOWER(SPLIT_PART(c.email, '@', 2)) IN ('gmail.com', 'yahoo.com', 'outlook.com', 'hotmail.com', 'proton.me', 'icloud.com')
    ),
    pairs AS (  -- submission and MQL meet on contact_id; an MQL that did not exist yet at as_of does not count
        SELECT
            t.submission_id, t."timestamp" AS submitted_at, t.form_id, t.form_name, t.page, t.campaign_id,
            t.source AS form_source, t.product_interest,
            COALESCE(t.contact_id, me.contact_id) AS contact_id,
            me.mql_id, me.mql_timestamp, me.priority, me.source AS mql_source,
            me.owner_at_mql, me.current_owner, me.status_today, me.trigger_submission_id,
            ROW_NUMBER() OVER (
                PARTITION BY t.submission_id
                ORDER BY (me.trigger_submission_id = t.submission_id) DESC NULLS LAST,  -- the MQL this submission triggered
                         ABS(EXTRACT(EPOCH FROM (me.mql_timestamp - t."timestamp")))      -- else the contact's closest MQL
            ) AS pair_rank
        FROM form_submissions t
            FULL JOIN mql_events me
                ON me.contact_id = t.contact_id
               AND me.mql_timestamp <= (SELECT as_of FROM params)
    ),
    inputs AS (  -- one row per submission, plus one per MQL that has no submission (list imports)
        SELECT
            p.contact_id,
            CASE WHEN p.submission_id IS NULL THEN 'list_import' ELSE 'form_submission' END AS item_type,
            COALESCE(p.submitted_at, p.mql_timestamp) AS input_at,
            p.submission_id, p.form_id, p.form_name, p.page, p.campaign_id, p.form_source, p.product_interest,
            p.mql_id, p.mql_timestamp, p.priority, p.mql_source, p.owner_at_mql, p.current_owner, p.status_today,
            CASE
                WHEN p.mql_id IS NULL THEN 'none'
                WHEN p.submission_id IS NULL THEN 'list_import'
                WHEN p.trigger_submission_id = p.submission_id THEN 'trigger'
                ELSE 'contact_nearest'
            END AS matched_by,
            CASE
                WHEN p.mql_id IS NULL THEN NULL
                WHEN p.priority = 'P1' THEN p.mql_timestamp + INTERVAL '24 hours'
                ELSE rc.add_bdays(p.mql_timestamp, 5)
            END AS window_end
        FROM pairs p
        WHERE p.submission_id IS NULL OR p.pair_rank = 1
    ),
    activity AS (  -- only the activity inside this MQL's own window
        SELECT
            i.mql_id,
            COUNT(*) FILTER (WHERE aa."timestamp" BETWEEN i.mql_timestamp AND i.window_end) AS n_activities_in_window,
            MIN(aa."timestamp") FILTER (WHERE aa."timestamp" >= i.mql_timestamp) AS first_activity_at,
            STRING_AGG(DISTINCT aa.type, ', ') FILTER (WHERE aa."timestamp" BETWEEN i.mql_timestamp AND i.window_end) AS activity_types_in_window
        FROM inputs i
            JOIN ad_activity aa ON aa.contact_id = i.contact_id AND aa."timestamp" <= (SELECT as_of FROM params)
        WHERE i.mql_id IS NOT NULL
        GROUP BY i.mql_id
    ),
    opps AS (  -- opportunities created after the MQL
        SELECT
            i.mql_id,
            COUNT(*) AS n_opps_after_mql,
            SUM(o.amount) AS opp_amount_after_mql,
            MIN(o.created_date) AS first_opp_at
        FROM inputs i
            JOIN opportunities o ON o.contact_id = i.contact_id AND o.created_date >= i.mql_timestamp::date
                                    AND o.created_date <= (SELECT as_of FROM params)::date
        WHERE i.mql_id IS NOT NULL
        GROUP BY i.mql_id
    ),
    first_status_update AS (
        SELECT DISTINCT ON (msh.mql_id)
            msh.mql_id,
            msh.changed_at AS first_status_update_at,
            msh.new_status AS first_status_update_to,
            msh.changed_by AS first_status_update_by,
            msh.changed_by_user AS first_status_update_by_user,
            msh.note AS first_status_update_note
        FROM mql_status_history msh, params p
        WHERE msh.new_status <> 'MQL' AND msh.changed_at <= p.as_of
        ORDER BY msh.mql_id, msh.changed_at, msh.history_id
    ),
    territory AS (  -- one row per account, so several changes do not multiply rows
        SELECT
            tc.account_id,
            COUNT(*) AS n_territory_changes,
            MAX(tc.effective_date) AS last_territory_change_on,
            (ARRAY_AGG(tc.old_ad ORDER BY tc.effective_date DESC))[1] AS last_territory_old_ad,
            (ARRAY_AGG(tc.new_ad ORDER BY tc.effective_date DESC))[1] AS last_territory_new_ad
        FROM territory_changes tc
        WHERE tc.effective_date <= (SELECT as_of FROM params)::date
        GROUP BY tc.account_id
    ),
    base AS (
        SELECT
            i.contact_id, i.item_type, i.input_at, i.submission_id, i.form_id, i.form_name, i.page,
            i.form_source, i.product_interest,
            i.campaign_id, cp.name AS campaign_name, cp.type AS campaign_type, cp.channel AS campaign_channel,
            cp.region AS campaign_region, cp.product AS campaign_product,
            i.mql_id, i.matched_by, i.mql_timestamp, i.priority, i.mql_source, i.window_end,
            i.owner_at_mql, i.current_owner, i.status_today,
            c.account_id, c.title, c.seniority, c.function, c.country AS contact_country,
            LOWER(SPLIT_PART(c.email, '@', 2)) AS email_domain, c.lifecycle_stage, c.created_date AS contact_created_on,
            a.account_name, a.segment, a.region, a.country AS account_country, a.employee_band, a.fit_tier,
            a.customer_status, a.products_owned, a.renewal_date, a.account_owner, a.ad_owner, a.cs_owner,
            ao.name AS account_owner_name, ao.active AS account_owner_active, ao.end_date AS account_owner_end_date,
            rl.assigned_at, rl.assigned_to, rl.assigned_by, rl.reason AS routing_reason,
            ad.name AS assigned_ad_name, ad.region AS assigned_ad_region, ad.active AS assigned_ad_active,
            ad.end_date AS assigned_ad_end_date,
            (ad.end_date IS NOT NULL AND ad.end_date <= rl.assigned_at::date) AS assigned_ad_gone_at_assignment,
            COALESCE(tr.n_territory_changes, 0) AS n_territory_changes,
            tr.last_territory_change_on, tr.last_territory_old_ad, tr.last_territory_new_ad,
            EXISTS (
                SELECT 1 FROM territory_changes tc
                WHERE tc.account_id = c.account_id AND tc.old_ad = rl.assigned_to
                  AND tc.effective_date <= LEAST(i.mql_timestamp::date, p.as_of::date)
            ) AS assigned_to_is_old_ad,
            nl.channel AS alert_channel, nl.sent_at AS alert_sent_at, nl.delivered AS alert_delivered, nl.error AS alert_error,
            COALESCE(act.n_activities_in_window, 0) AS n_activities_in_window,
            act.first_activity_at, act.activity_types_in_window,
            COALESCE(o.n_opps_after_mql, 0) AS n_opps_after_mql, o.opp_amount_after_mql, o.first_opp_at,
            fsu.first_status_update_at, fsu.first_status_update_to, fsu.first_status_update_by,
            fsu.first_status_update_by_user, fsu.first_status_update_note,
            (LOWER(SPLIT_PART(c.email, '@', 2)) IN ('gmail.com', 'yahoo.com', 'outlook.com', 'hotmail.com', 'proton.me', 'icloud.com')) AS is_free_email,
            p.as_of
        FROM inputs i
            CROSS JOIN params p
            CROSS JOIN freemail fm
            LEFT JOIN contacts c ON c.contact_id = i.contact_id
            LEFT JOIN accounts a ON a.account_id = c.account_id
            LEFT JOIN team ao ON ao.user_id = a.account_owner
            LEFT JOIN routing_log rl ON rl.mql_id = i.mql_id AND rl.assigned_at <= p.as_of
            LEFT JOIN team ad ON ad.user_id = rl.assigned_to
            LEFT JOIN territory tr ON tr.account_id = a.account_id
            LEFT JOIN notifications_log nl ON nl.mql_id = i.mql_id AND nl.sent_at <= p.as_of
            LEFT JOIN campaigns cp ON cp.campaign_id = i.campaign_id
            LEFT JOIN activity act ON act.mql_id = i.mql_id
            LEFT JOIN opps o ON o.mql_id = i.mql_id
            LEFT JOIN first_status_update fsu ON fsu.mql_id = i.mql_id
        WHERE i.input_at <= p.as_of
    )
SELECT
    b.*,
    (b.first_status_update_at IS NOT NULL AND b.first_status_update_at <= b.window_end) AS status_updated_in_window,
    (b.n_activities_in_window > 0) AS activity_in_window,
    CASE
        WHEN b.mql_id IS NULL AND b.item_type = 'form_submission' AND b.is_free_email
             AND b.input_at > (SELECT stop_at FROM freemail) THEN 'excluded'
        WHEN b.mql_id IS NULL THEN 'unworked'
        WHEN b.first_status_update_at IS NOT NULL AND b.first_status_update_at <= b.window_end THEN 'worked'
        WHEN b.window_end > b.as_of THEN 'within_window'
        ELSE 'unworked'
    END AS outcome
FROM base b
ORDER BY b.input_at;
