#!/usr/bin/env bash
# Rebuilds the quillon DB from ../packet. Usage: ./load.sh
set -euo pipefail
cd "$(dirname "$0")"
psql -d postgres -tc "SELECT 1 FROM pg_database WHERE datname='quillon'" | grep -q 1 || createdb quillon
psql -d quillon -v ON_ERROR_STOP=1 -q -f schema.sql
for t in accounts contacts form_submissions mql_events mql_status_history routing_log notifications_log \
         ad_activity campaigns opportunities team territory_changes marketing_ops_changelog weekly_report; do
  psql -d quillon -v ON_ERROR_STOP=1 -q -c "\copy $t FROM '../packet/$t.csv' WITH (FORMAT csv, HEADER true, NULL '')"
done
psql -d quillon -v ON_ERROR_STOP=1 -q -f constraints.sql
psql -d quillon -v ON_ERROR_STOP=1 -q -f comments.sql
psql -d quillon -Atc "SELECT 'accounts',count(*) FROM accounts UNION ALL SELECT 'contacts',count(*) FROM contacts UNION ALL SELECT 'form_submissions',count(*) FROM form_submissions UNION ALL SELECT 'mql_events',count(*) FROM mql_events UNION ALL SELECT 'mql_status_history',count(*) FROM mql_status_history UNION ALL SELECT 'routing_log',count(*) FROM routing_log UNION ALL SELECT 'notifications_log',count(*) FROM notifications_log UNION ALL SELECT 'ad_activity',count(*) FROM ad_activity UNION ALL SELECT 'campaigns',count(*) FROM campaigns UNION ALL SELECT 'opportunities',count(*) FROM opportunities UNION ALL SELECT 'team',count(*) FROM team UNION ALL SELECT 'territory_changes',count(*) FROM territory_changes UNION ALL SELECT 'marketing_ops_changelog',count(*) FROM marketing_ops_changelog UNION ALL SELECT 'weekly_report',count(*) FROM weekly_report"
