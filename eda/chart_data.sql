/* chart_data — data behind unworked_causes_chart.html: one row per period x segment.
Segments: failure buckets 1-9 = attributable excess (Table A); 'baseline_in_failure' = unworked MQLs inside failure buckets that the control rate
says would have been unworked anyway (n x control rate); 'no_failure' = unworked MQLs in no failure bucket (bucket 10).
Per period the segments sum to X (561 pre-drop, 199 post-drop); reconciles to 760. Requires attribution.sql (eda.mql_attr, eda.attr_cells). */
\echo '== chart data: period, segment, MQLs unworked (rounded to 1 decimal)'
WITH cells AS (SELECT period, bucket, sum(u) u, sum(ex) ex FROM eda.attr_cells GROUP BY 1,2),
seg AS (
  SELECT period, bucket::text seg, GREATEST(ex,0) v FROM cells WHERE bucket<=9
  UNION ALL SELECT period, 'baseline_in_failure', sum(u - GREATEST(ex,0)) FROM cells WHERE bucket<=9 GROUP BY 1
  UNION ALL SELECT period, 'no_failure', u FROM cells WHERE bucket=10)
SELECT period, seg, round(v::numeric,1) unworked FROM seg ORDER BY period DESC, CASE WHEN seg ~ '^[0-9]+$' THEN seg::int WHEN seg='baseline_in_failure' THEN 20 ELSE 21 END;
\echo '== check: sums per period (561 / 199) and total 760'
WITH cells AS (SELECT period, bucket, sum(u) u, sum(ex) ex FROM eda.attr_cells GROUP BY 1,2),
seg AS (
  SELECT period, GREATEST(ex,0) v FROM cells WHERE bucket<=9
  UNION ALL SELECT period, sum(u - GREATEST(ex,0)) FROM cells WHERE bucket<=9 GROUP BY 1
  UNION ALL SELECT period, u FROM cells WHERE bucket=10)
SELECT period, round(sum(v)::numeric,1) total FROM seg GROUP BY ROLLUP(period) ORDER BY 1 DESC NULLS LAST;
\echo '== MQLs per period (for the bar captions)'
SELECT period, count(*) mqls, sum(unworked::int) unworked FROM eda.mql_attr GROUP BY 1 ORDER BY 1 DESC;

/* Charts 1 and 3 inputs. Chart 1: raw unworked MQLs per bucket (no baseline split). Chart 3: unworked MQLs by cause (excess, as chart 2) plus submissions that never became MQLs (I18), same periods (eda.period on submission week). */
\echo '== chart 1: raw unworked per bucket and period (u), with floored excess (ex)'
SELECT period, bucket, sum(u) u, round(GREATEST(sum(ex),0)::numeric,1) ex FROM eda.attr_cells GROUP BY 1,2 ORDER BY 1 DESC,2;
\echo '== chart 3: submissions that never became an MQL, by period and kind'
SELECT eda.period(date_trunc('week',fs."timestamp")::date) period,
  CASE WHEN fs.form_id IN ('frm_demo_v2','frm_contact_v2') THEN 'hand_raiser' ELSE 'newsletter_guide' END kind, count(*) n
FROM form_submissions fs LEFT JOIN mql_events m ON m.trigger_submission_id=fs.submission_id
WHERE m.mql_id IS NULL GROUP BY 1,2 ORDER BY 1 DESC,2;
