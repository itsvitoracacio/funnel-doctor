-- Two labels per table: [group | layer]
--   group: Entities, Event logs, Reporting, Documentation
--   layer: source = recorded by a system or person; derived = computed from other tables or rules
COMMENT ON TABLE accounts IS '[Entities | source] CRM accounts. account_owner = AE, ad_owner = AD, cs_owner = CSM (customers only).';
COMMENT ON TABLE contacts IS '[Entities | source] CRM people. account_id blank if unmatched. lifecycle_stage is a current snapshot at contact grain.';
COMMENT ON TABLE opportunities IS '[Entities | source] Open and recent closed opportunities. No owner column.';
COMMENT ON TABLE team IS '[Entities | source] Sellers, CSMs and the system queue, with role, region, active flag, end date.';
COMMENT ON TABLE campaigns IS '[Entities | source] Campaigns with type, channel, product, region, dates, spend in USD.';
COMMENT ON TABLE form_submissions IS '[Event logs | source] Every form fill. Some forms (v2 demo/contact) never produced MQLs.';
COMMENT ON TABLE territory_changes IS '[Event logs | source] Account moves between ADs with effective dates.';
COMMENT ON TABLE mql_status_history IS '[Event logs | source] Every status change on an MQL. Chain is continuous: old_status = previous new_status.';
COMMENT ON TABLE routing_log IS '[Event logs | source] Who each MQL was assigned to, when, and why. One row per MQL.';
COMMENT ON TABLE notifications_log IS '[Event logs | source] Slack alerts sent about an MQL. 61 undelivered (channel_not_found).';
COMMENT ON TABLE ad_activity IS '[Event logs | source] Calls, emails, meetings and tasks logged by ADs and AEs.';
COMMENT ON TABLE mql_events IS '[Event logs | derived] One row per MQL. Rows come from qualifying form submissions plus list imports; status_today is a snapshot of mql_status_history; priority and owners come from rules.';
COMMENT ON TABLE weekly_report IS '[Reporting | derived] Weekly MQLs created and worked, as the team reports it today.';
COMMENT ON TABLE marketing_ops_changelog IS '[Documentation | source] Marketing ops informal log of system and rule changes. May be incomplete.';
