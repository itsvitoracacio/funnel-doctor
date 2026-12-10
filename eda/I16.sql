/* I16 — Seller action.
Hypothesis: ADs don't trust the priority label (P1 not worked faster or more than P2).
Refuted if: the P1 vs P2 worked-rate gap stays at least 15 pts in the post-drop period. Reconciles to 1,107 (P1 112, P2 995). */
\echo '== P1 vs P2 by period (reconcile 875 / 232)'
SELECT period, priority, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n FROM eda.mql_base GROUP BY 1,2 ORDER BY 1 DESC,2;
\echo '== gap P1-P2 (pts) by period, all MQLs and real-owner delivered only (no queue, no import, delivered alert, active AD)'
SELECT period, round(100*(avg(worked_bus::int) FILTER (WHERE priority='P1') - avg(worked_bus::int) FILTER (WHERE priority='P2')),1) gap_all,
  round(100*(avg(worked_bus::int) FILTER (WHERE priority='P1' AND owner_role='AD' AND owner_active AND alert_delivered) - avg(worked_bus::int) FILTER (WHERE priority='P2' AND owner_role='AD' AND owner_active AND alert_delivered)),1) gap_clean,
  count(*) FILTER (WHERE priority='P1' AND owner_role='AD' AND owner_active AND alert_delivered) n_p1_clean,
  count(*) FILTER (WHERE priority='P2' AND owner_role='AD' AND owner_active AND alert_delivered) n_p2_clean
FROM eda.mql_base GROUP BY 1 ORDER BY 1 DESC;
\echo '== P1 vs P2 clean (real owner, delivered, active AD) by period: n and rate'
SELECT period, priority, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base WHERE owner_role='AD' AND owner_active AND alert_delivered GROUP BY 1,2 ORDER BY 1 DESC,2;
\echo '== hand-raiser forms separately (demo, partner, contact), by period'
SELECT period, CASE WHEN trigger_form_id LIKE 'frm_demo%' THEN 'demo' WHEN trigger_form_id LIKE 'frm_partner%' THEN 'partner' WHEN trigger_form_id LIKE 'frm_contact%' THEN 'contact' END form,
  priority, count(*) n, sum(worked_bus::int) w, round(100.0*avg(worked_bus::int),1) pct, count(*)<20 low_n
FROM eda.mql_base WHERE form_group='hand-raiser' GROUP BY 1,2,3 ORDER BY 1 DESC,2;
\echo '== weekly worked rate P1 vs P2'
SELECT wk, count(*) FILTER (WHERE priority='P1') n_p1, round(100.0*avg(worked_bus::int) FILTER (WHERE priority='P1'),1) p1_pct,
  count(*) FILTER (WHERE priority='P2') n_p2, round(100.0*avg(worked_bus::int) FILTER (WHERE priority='P2'),1) p2_pct FROM eda.mql_base GROUP BY 1 ORDER BY 1;
\echo '== time to first change (hours) for MQLs worked in window: P1 vs P2, by period'
SELECT period, priority, count(*) n, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM first_change_at-mql_timestamp)/3600)::numeric,1) p50_h,
  round(avg(extract(epoch FROM first_change_at-mql_timestamp)/3600)::numeric,1) mean_h,
  round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM first_change_at-mql_timestamp)/ NULLIF(extract(epoch FROM window_end_bus-mql_timestamp),0))::numeric*100,1) p50_pct_of_window
FROM eda.mql_base WHERE worked_bus GROUP BY 1,2 ORDER BY 1 DESC,2;
\echo '== P1 post-drop: all 16 MQLs: form, owner, alert delivered, worked'
SELECT mql_id, trigger_form_id, owner_at_mql, alert_delivered, worked_bus FROM eda.mql_base WHERE period='post-drop' AND priority='P1' ORDER BY mql_timestamp;
