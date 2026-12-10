-- Primary and foreign keys, added after load so DBeaver can draw the ER diagram.
-- Data was checked first (checks.sql): no duplicate keys, no orphans.
ALTER TABLE accounts ADD PRIMARY KEY (account_id);
ALTER TABLE contacts ADD PRIMARY KEY (contact_id);
ALTER TABLE team ADD PRIMARY KEY (user_id);
ALTER TABLE campaigns ADD PRIMARY KEY (campaign_id);
ALTER TABLE form_submissions ADD PRIMARY KEY (submission_id);
ALTER TABLE mql_events ADD PRIMARY KEY (mql_id);
ALTER TABLE mql_status_history ADD PRIMARY KEY (history_id);
ALTER TABLE routing_log ADD PRIMARY KEY (routing_id);
ALTER TABLE notifications_log ADD PRIMARY KEY (notification_id);
ALTER TABLE ad_activity ADD PRIMARY KEY (activity_id);
ALTER TABLE opportunities ADD PRIMARY KEY (opp_id);

ALTER TABLE accounts ADD FOREIGN KEY (account_owner) REFERENCES team(user_id);
ALTER TABLE accounts ADD FOREIGN KEY (ad_owner) REFERENCES team(user_id);
ALTER TABLE accounts ADD FOREIGN KEY (cs_owner) REFERENCES team(user_id);
ALTER TABLE contacts ADD FOREIGN KEY (account_id) REFERENCES accounts(account_id);
ALTER TABLE opportunities ADD FOREIGN KEY (account_id) REFERENCES accounts(account_id);
ALTER TABLE opportunities ADD FOREIGN KEY (contact_id) REFERENCES contacts(contact_id);
ALTER TABLE territory_changes ADD FOREIGN KEY (account_id) REFERENCES accounts(account_id);
ALTER TABLE territory_changes ADD FOREIGN KEY (old_ad) REFERENCES team(user_id);
ALTER TABLE territory_changes ADD FOREIGN KEY (new_ad) REFERENCES team(user_id);
ALTER TABLE form_submissions ADD FOREIGN KEY (contact_id) REFERENCES contacts(contact_id);
ALTER TABLE form_submissions ADD FOREIGN KEY (campaign_id) REFERENCES campaigns(campaign_id);
ALTER TABLE mql_events ADD FOREIGN KEY (contact_id) REFERENCES contacts(contact_id);
ALTER TABLE mql_events ADD FOREIGN KEY (trigger_submission_id) REFERENCES form_submissions(submission_id);
ALTER TABLE mql_events ADD FOREIGN KEY (owner_at_mql) REFERENCES team(user_id);
ALTER TABLE mql_events ADD FOREIGN KEY (current_owner) REFERENCES team(user_id);
ALTER TABLE mql_status_history ADD FOREIGN KEY (mql_id) REFERENCES mql_events(mql_id);
ALTER TABLE mql_status_history ADD FOREIGN KEY (changed_by_user) REFERENCES team(user_id);
ALTER TABLE routing_log ADD FOREIGN KEY (mql_id) REFERENCES mql_events(mql_id);
ALTER TABLE routing_log ADD FOREIGN KEY (assigned_to) REFERENCES team(user_id);
ALTER TABLE notifications_log ADD FOREIGN KEY (mql_id) REFERENCES mql_events(mql_id);
ALTER TABLE notifications_log ADD FOREIGN KEY (recipient) REFERENCES team(user_id);
ALTER TABLE ad_activity ADD FOREIGN KEY (contact_id) REFERENCES contacts(contact_id);
ALTER TABLE ad_activity ADD FOREIGN KEY (account_id) REFERENCES accounts(account_id);
ALTER TABLE ad_activity ADD FOREIGN KEY (user_id) REFERENCES team(user_id);
