-- 仅在公开演示环境执行。独立角色不授予菜单或业务数据权限。
START TRANSACTION;
INSERT INTO sys_role (role_name, role_key, role_sort, data_scope, status, create_time)
SELECT '演示访客', 'flowmind_demo', 99, '5', '0', NOW()
WHERE NOT EXISTS (SELECT 1 FROM sys_role WHERE role_key = 'flowmind_demo');

INSERT INTO sys_user (user_name, nick_name, password, pwd_update_date, create_time)
SELECT 'flowmind_demo', '演示用户', SHA2(RANDOM_BYTES(32), 256), NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM sys_user WHERE user_name = 'flowmind_demo');

INSERT INTO sys_user_role (user_id, role_id)
SELECT u.user_id, r.role_id FROM sys_user u CROSS JOIN sys_role r
WHERE u.user_name = 'flowmind_demo' AND r.role_key = 'flowmind_demo'
  AND NOT EXISTS (SELECT 1 FROM sys_user_role ur WHERE ur.user_id = u.user_id);
COMMIT;
