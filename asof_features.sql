-- Keys and cutoffs are explicit so a post-snapshot observation cannot alter features.
WITH history AS (
    SELECT s.account_id, o.observed_on, o.utilization, o.dpd, o.paid_share,
           ROW_NUMBER() OVER (
               PARTITION BY s.account_id ORDER BY o.observed_on DESC
           ) AS recency
    FROM snapshots s
    JOIN observations o ON s.account_id = o.account_id
      AND o.observed_on <= s.snapshot_date
      AND o.observed_on >= DATE(s.snapshot_date, '-62 days')
),
folded AS (
    SELECT account_id,
           COUNT(*) AS history_count,
           MAX(CASE WHEN recency=1 THEN utilization END) AS util_now,
           MAX(CASE WHEN recency=1 THEN utilization END)
             - MAX(CASE WHEN recency=3 THEN utilization END) AS util_change,
           MAX(CASE WHEN recency=1 THEN dpd END) AS current_dpd,
           AVG(CASE WHEN recency<=3 THEN paid_share END) AS paid_share_3m,
           SUM(CASE WHEN recency<=3 AND dpd>=15 THEN 1 ELSE 0 END) AS late_months
    FROM history GROUP BY account_id
),
labels AS (
    SELECT s.account_id, COUNT(e.event_date) > 0 AS event_90d
    FROM snapshots s LEFT JOIN events e ON s.account_id=e.account_id
      AND e.event_date > s.snapshot_date
      AND e.event_date <= DATE(s.snapshot_date, '+90 days')
    GROUP BY s.account_id
)
SELECT s.*, f.history_count, f.util_now, f.util_change, f.current_dpd,
       f.paid_share_3m, f.late_months, l.event_90d
FROM snapshots s JOIN folded f USING(account_id) JOIN labels l USING(account_id)
WHERE f.history_count=3
ORDER BY s.snapshot_date,s.account_id;
