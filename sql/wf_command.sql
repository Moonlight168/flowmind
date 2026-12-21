-- Apply to the FlowMind business database before deploying services that use command IDs.
CREATE TABLE IF NOT EXISTS wf_command (
  user_id BIGINT NOT NULL,
  command_name VARCHAR(180) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  request_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  result MEDIUMTEXT,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, command_name, request_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
