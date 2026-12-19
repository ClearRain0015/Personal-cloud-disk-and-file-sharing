# 自动化测试执行索引

2026-12-13 首轮执行，2026-12-15 在独立 MySQL 8.4.13 实例执行 Django 测试。E001–E105 沿用首轮编号，E106–E119 对应新增的交付测试，E120 补录目录排序，E121–E130 对应 2026-12-16 新增的组件和页面测试，E131–E142 对应同日新增的架构回归测试。E143–E154 对应 2026-12-17 的中文词库、个人信息与 PDF OCR 回归。E155–E165 对应 main 两条开发线整合验证。点击方法名可查看输入、断言和并发条件。故障注入产生的重试日志与最终断言分开判读。

[逐项用例](test-cases.md) · [回归报告](test-report.md)

## test_accounts.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e001"></a>E001 | AccountTests.[test_registration_stores_a_password_hash](../tests/test_accounts.py#L18) | ok | [F01](test-cases.md#f01) |
| <a id="e002"></a>E002 | AccountTests.[test_correct_login_rotates_session_and_records_audit](../tests/test_accounts.py#L28) | ok | [F02](test-cases.md#f02)、[S02](test-cases.md#s02) |
| <a id="e003"></a>E003 | AccountTests.[test_bad_login_records_denial](../tests/test_accounts.py#L38) | ok | [F03](test-cases.md#f03)、[S01](test-cases.md#s01) |
| <a id="e004"></a>E004 | AccountTests.[test_logout_requires_post_and_clears_session](../tests/test_accounts.py#L46) | ok | [F04](test-cases.md#f04)、[S02](test-cases.md#s02) |
| <a id="e005"></a>E005 | AccountTests.[test_password_update_preserves_current_session](../tests/test_accounts.py#L53) | ok | [F05](test-cases.md#f05) |
| <a id="e006"></a>E006 | AccountTests.[test_profile_updates_current_user](../tests/test_accounts.py#L68) | ok | [F06](test-cases.md#f06) |
| <a id="e007"></a>E007 | AccountTests.[test_login_limit_is_shared_between_clients](../tests/test_accounts.py#L76) | ok | [S01](test-cases.md#s01) |
| <a id="e008"></a>E008 | AccountTests.[test_csrf_blocks_profile_changes](../tests/test_accounts.py#L86) | ok | [S04](test-cases.md#s04) |
| <a id="e009"></a>E009 | AccountTests.[test_secure_session_cookie_attributes](../tests/test_accounts.py#L92) | ok | [S02](test-cases.md#s02) |
| <a id="e010"></a>E010 | AccountTests.[test_audit_history_requires_permission](../tests/test_accounts.py#L101) | ok | [F24](test-cases.md#f24)、[S07](test-cases.md#s07) |
| <a id="e011"></a>E011 | AccountTests.[test_proxy_ip_is_used_in_audit](../tests/test_accounts.py#L109) | ok | [S13](test-cases.md#s13) |

## test_content_safety.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e012"></a>E012 | ContentTests.[test_unicode_rules_and_exception](../tests/test_content_safety.py#L69) | ok | [S18](test-cases.md#s18) |
| <a id="e013"></a>E013 | ContentTests.[test_dlp_without_matched_values](../tests/test_content_safety.py#L83) | ok | [F40](test-cases.md#f40)、[S18](test-cases.md#s18) |
| <a id="e014"></a>E014 | ContentTests.[test_digest_block_and_owner_scope](../tests/test_content_safety.py#L97) | ok | [F39](test-cases.md#f39)、[S11](test-cases.md#s11)、[S18](test-cases.md#s18) |
| <a id="e015"></a>E015 | ContentTests.[test_old_share_is_stopped_by_policy_change_and_quarantine](../tests/test_content_safety.py#L113) | ok | [S19](test-cases.md#s19) |
| <a id="e016"></a>E016 | ContentTests.[test_download_confirmation_is_bound_to_file_and_session](../tests/test_content_safety.py#L128) | ok | [S21](test-cases.md#s21) |
| <a id="e017"></a>E017 | ContentTests.[test_executable_confirmation_before_counting](../tests/test_content_safety.py#L141) | ok | [F40](test-cases.md#f40)、[S21](test-cases.md#s21) |
| <a id="e018"></a>E018 | ContentTests.[test_failure_retry_and_malware](../tests/test_content_safety.py#L165) | ok | [S19](test-cases.md#s19) |
| <a id="e019"></a>E019 | ContentTests.[test_legacy_backfill_and_integrity](../tests/test_content_safety.py#L177) | ok | [F39](test-cases.md#f39)、[S19](test-cases.md#s19) |
| <a id="e020"></a>E020 | ContentTests.[test_pending_quota_and_retry](../tests/test_content_safety.py#L189) | ok | [S19](test-cases.md#s19) |
| <a id="e021"></a>E021 | ContentTests.[test_reuse_requires_matching_engine_and_owner](../tests/test_content_safety.py#L205) | ok | [S19](test-cases.md#s19) |
| <a id="e022"></a>E022 | ContentTests.[test_pdf_text](../tests/test_content_safety.py#L213) | ok | [F38](test-cases.md#f38) |
| <a id="e023"></a>E023 | ContentTests.[test_archive_and_office_text](../tests/test_content_safety.py#L218) | ok | [F38](test-cases.md#f38)、[S20](test-cases.md#s20) |
| <a id="e024"></a>E024 | ContentTests.[test_image_ocr](../tests/test_content_safety.py#L231) | ok | [F38](test-cases.md#f38)、[S18](test-cases.md#s18) |
| <a id="e025"></a>E025 | ContentTests.[test_admin_import_and_review](../tests/test_content_safety.py#L239) | ok | [F41](test-cases.md#f41)、[S22](test-cases.md#s22) |

## test_drive.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e026"></a>E026 | DriveTests.[test_create_folder_in_root_and_reject_duplicate](../tests/test_drive.py#L47) | ok | [F07](test-cases.md#f07) |
| <a id="e027"></a>E027 | DriveTests.[test_delete_empty_folder_and_protect_root](../tests/test_drive.py#L53) | ok | [F08](test-cases.md#f08) |
| <a id="e028"></a>E028 | DriveTests.[test_nonempty_folder_is_preserved](../tests/test_drive.py#L60) | ok | [F09](test-cases.md#f09) |
| <a id="e029"></a>E029 | DriveTests.[test_upload_records_size_type_and_quota](../tests/test_drive.py#L66) | ok | [F10](test-cases.md#f10)、[S06](test-cases.md#s06) |
| <a id="e030"></a>E030 | DriveTests.[test_owner_downloads_as_attachment](../tests/test_drive.py#L75) | ok | [F11](test-cases.md#f11)、[S15](test-cases.md#s15) |
| <a id="e031"></a>E031 | DriveTests.[test_rename_keeps_private_key](../tests/test_drive.py#L82) | ok | [F12](test-cases.md#f12)、[S05](test-cases.md#s05) |
| <a id="e032"></a>E032 | DriveTests.[test_move_to_owned_folder](../tests/test_drive.py#L91) | ok | [F13](test-cases.md#f13) |
| <a id="e033"></a>E033 | DriveTests.[test_search_contains_owned_file_metadata](../tests/test_drive.py#L99) | ok | [F14](test-cases.md#f14) |
| <a id="e034"></a>E034 | DriveTests.[test_quota_rejects_upload](../tests/test_drive.py#L106) | ok | [F15](test-cases.md#f15)、[S10](test-cases.md#s10) |
| <a id="e035"></a>E035 | DriveTests.[test_delete_reclaims_quota_and_preserves_audit](../tests/test_drive.py#L112) | ok | [F16](test-cases.md#f16)、[S07](test-cases.md#s07) |
| <a id="e036"></a>E036 | DriveTests.[test_cleanup_failure_is_retryable_once](../tests/test_drive.py#L123) | ok | [F16](test-cases.md#f16)、[S10](test-cases.md#s10) |
| <a id="e037"></a>E037 | DriveTests.[test_other_user_cannot_list_or_read_private_file](../tests/test_drive.py#L135) | ok | [S09](test-cases.md#s09)、[S11](test-cases.md#s11) |
| <a id="e038"></a>E038 | DriveTests.[test_move_rejects_foreign_folder](../tests/test_drive.py#L144) | ok | [S11](test-cases.md#s11) |
| <a id="e039"></a>E039 | DriveTests.[test_unexpected_file_format_is_rejected](../tests/test_drive.py#L153) | ok | [S06](test-cases.md#s06) |
| <a id="e040"></a>E040 | DriveTests.[test_large_body_is_rejected_before_publishing](../tests/test_drive.py#L159) | ok | [S10](test-cases.md#s10) |
| <a id="e041"></a>E041 | DriveTests.[test_display_name_must_be_a_single_name](../tests/test_drive.py#L163) | ok | [S05](test-cases.md#s05) |
| <a id="e042"></a>E042 | DriveTests.[test_display_name_does_not_determine_path](../tests/test_drive.py#L167) | ok | [S05](test-cases.md#s05) |
| <a id="e043"></a>E043 | QuotaConcurrencyTests.[test_two_concurrent_uploads_cannot_exceed_quota](../tests/test_drive.py#L177) | ok | [S10](test-cases.md#s10) |

## test_drive_api.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e044"></a>E044 | DriveApiTests.[test_session_and_protected_reads](../tests/test_drive_api.py#L30) | ok | [F31](test-cases.md#f31) |
| <a id="e045"></a>E045 | DriveApiTests.[test_new_account_space_and_existing_quota](../tests/test_drive_api.py#L48) | ok | [F31](test-cases.md#f31) |
| <a id="e046"></a>E046 | DriveApiTests.[test_directory_and_search](../tests/test_drive_api.py#L61) | ok | [F32](test-cases.md#f32) |
| <a id="e047"></a>E047 | DriveApiTests.[test_independent_pagination](../tests/test_drive_api.py#L84) | ok | [F32](test-cases.md#f32) |
| <a id="e120"></a>E120 | DriveApiTests.[test_sorting_files_and_search](../tests/test_drive_api.py#L102) | ok | [F32](test-cases.md#f32) |
| <a id="e048"></a>E048 | DriveApiTests.[test_foreign_missing_and_invalid_folder](../tests/test_drive_api.py#L120) | ok | [F32](test-cases.md#f32)、[S03](test-cases.md#s03)、[S11](test-cases.md#s11) |
| <a id="e049"></a>E049 | DriveApiTests.[test_grant_initializes_and_upload_uses_new_quota](../tests/test_drive_api.py#L133) | ok | [F33](test-cases.md#f33) |
| <a id="e050"></a>E050 | DriveApiTests.[test_invalid_grant_and_outer_rollback](../tests/test_drive_api.py#L140) | ok | [F33](test-cases.md#f33) |
| <a id="e051"></a>E051 | DriveApiTests.[test_readonly_usage_check](../tests/test_drive_api.py#L151) | ok | [F42](test-cases.md#f42) |
| <a id="e052"></a>E052 | QuotaConcurrencyTests.[test_two_first_grants_accumulate](../tests/test_drive_api.py#L181) | ok | [F33](test-cases.md#f33) |

## test_points.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e053"></a>E053 | PointsTests.[test_daily_reward_and_replay_across_form_and_api](../tests/test_points.py#L35) | ok | [F34](test-cases.md#f34)、[S16](test-cases.md#s16) |
| <a id="e054"></a>E054 | PointsTests.[test_shanghai_midnight](../tests/test_points.py#L46) | ok | [F34](test-cases.md#f34)、[S16](test-cases.md#s16) |
| <a id="e055"></a>E055 | PointsTests.[test_replay_returns_original_after_later_transactions](../tests/test_points.py#L55) | ok | [F35](test-cases.md#f35)、[S17](test-cases.md#s17) |
| <a id="e056"></a>E056 | PointsTests.[test_form_key_remains_valid_for_api_retry](../tests/test_points.py#L68) | ok | [S17](test-cases.md#s17) |
| <a id="e057"></a>E057 | PointsTests.[test_five_checkins_allow_previously_rejected_upload](../tests/test_points.py#L81) | ok | [F36](test-cases.md#f36) |
| <a id="e058"></a>E058 | PointsTests.[test_cap_and_retry_of_last_pack](../tests/test_points.py#L98) | ok | [F37](test-cases.md#f37)、[S17](test-cases.md#s17) |
| <a id="e059"></a>E059 | PointsTests.[test_insufficient_and_invalid_requests](../tests/test_points.py#L111) | ok | [F37](test-cases.md#f37) |
| <a id="e060"></a>E060 | PointsTests.[test_account_isolation](../tests/test_points.py#L120) | ok | [F35](test-cases.md#f35)、[S17](test-cases.md#s17) |
| <a id="e061"></a>E061 | PointsTests.[test_csrf_and_authentication](../tests/test_points.py#L130) | ok | [S04](test-cases.md#s04) |
| <a id="e062"></a>E062 | PointsTests.[test_failure_after_credit_rolls_back_and_allows_retry](../tests/test_points.py#L141) | ok | [S17](test-cases.md#s17) |
| <a id="e063"></a>E063 | ConcurrentPointsTests.[test_concurrent_first_checkin](../tests/test_points.py#L176) | ok | [S16](test-cases.md#s16) |
| <a id="e064"></a>E064 | ConcurrentPointsTests.[test_concurrent_same_key_with_enough_for_four](../tests/test_points.py#L183) | ok | [S17](test-cases.md#s17) |
| <a id="e065"></a>E065 | ConcurrentPointsTests.[test_distinct_keys_compete_for_last_points](../tests/test_points.py#L194) | ok | [S17](test-cases.md#s17) |

## test_ported_features.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e066"></a>E066 | TrashTests.[test_trash_keeps_quota_and_restores_original_folder](../tests/test_ported_features.py#L42) | ok | [F25](test-cases.md#f25) |
| <a id="e067"></a>E067 | TrashTests.[test_restore_uses_root_when_original_folder_is_deleted](../tests/test_ported_features.py#L63) | ok | [F25](test-cases.md#f25) |
| <a id="e068"></a>E068 | TrashTests.[test_restore_name_collision_preserves_both_files](../tests/test_ported_features.py#L76) | ok | [F25](test-cases.md#f25) |
| <a id="e069"></a>E069 | TrashTests.[test_purge_releases_quota_once](../tests/test_ported_features.py#L90) | ok | [F26](test-cases.md#f26) |
| <a id="e070"></a>E070 | TrashTests.[test_purge_io_failure_keeps_quota_until_retry](../tests/test_ported_features.py#L104) | ok | [F26](test-cases.md#f26) |
| <a id="e071"></a>E071 | TrashTests.[test_other_user_cannot_list_restore_or_purge_items](../tests/test_ported_features.py#L116) | ok | [S11](test-cases.md#s11) |
| <a id="e072"></a>E072 | TrashConcurrencyTests.[test_restore_and_purge_choose_one_transition](../tests/test_ported_features.py#L129) | ok | [F26](test-cases.md#f26) |
| <a id="e073"></a>E073 | RecipientSharingTests.[test_recipient_can_sign_in_after_opening_link](../tests/test_ported_features.py#L178) | ok | [F27](test-cases.md#f27) |
| <a id="e074"></a>E074 | RecipientSharingTests.[test_wrong_account_has_no_metadata_or_download](../tests/test_ported_features.py#L192) | ok | [F27](test-cases.md#f27)、[S11](test-cases.md#s11) |
| <a id="e075"></a>E075 | RecipientSharingTests.[test_recipient_and_password_are_both_checked](../tests/test_ported_features.py#L205) | ok | [F27](test-cases.md#f27) |
| <a id="e076"></a>E076 | RecipientSharingTests.[test_old_unlocked_link_stays_invalid_after_restore](../tests/test_ported_features.py#L218) | ok | [F28](test-cases.md#f28)、[S12](test-cases.md#s12) |
| <a id="e077"></a>E077 | OperationsTests.[test_personal_activity_filters_actor_before_rendering](../tests/test_ported_features.py#L243) | ok | [F29](test-cases.md#f29) |
| <a id="e078"></a>E078 | OperationsTests.[test_operations_reuses_login_and_denies_regular_accounts](../tests/test_ported_features.py#L253) | ok | [F30](test-cases.md#f30)、[S11](test-cases.md#s11) |
| <a id="e079"></a>E079 | OperationsTests.[test_audit_operator_can_read_but_cannot_edit_or_manage_users](../tests/test_ported_features.py#L259) | ok | [F30](test-cases.md#f30)、[S07](test-cases.md#s07) |
| <a id="e080"></a>E080 | OperationsTests.[test_superuser_creates_user_and_audit_event](../tests/test_ported_features.py#L268) | ok | [F30](test-cases.md#f30) |

## test_sharing.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e081"></a>E081 | SharingTests.[test_create_stores_only_digest_and_password_hash](../tests/test_sharing.py#L60) | ok | [F17](test-cases.md#f17)、[S08](test-cases.md#s08) |
| <a id="e082"></a>E082 | SharingTests.[test_anonymous_guest_can_open_link](../tests/test_sharing.py#L71) | ok | [F18](test-cases.md#f18)、[S08](test-cases.md#s08) |
| <a id="e083"></a>E083 | SharingTests.[test_expired_link_refuses_entry](../tests/test_sharing.py#L79) | ok | [F21](test-cases.md#f21)、[S12](test-cases.md#s12) |
| <a id="e084"></a>E084 | SharingTests.[test_expired_session_proof_refuses_read](../tests/test_sharing.py#L84) | ok | [F21](test-cases.md#f21)、[S12](test-cases.md#s12) |
| <a id="e085"></a>E085 | SharingTests.[test_password_unlock_and_wrong_password](../tests/test_sharing.py#L92) | ok | [F19](test-cases.md#f19) |
| <a id="e086"></a>E086 | SharingTests.[test_unlock_attempts_are_limited](../tests/test_sharing.py#L102) | ok | [S01](test-cases.md#s01) |
| <a id="e087"></a>E087 | SharingTests.[test_download_limit_charges_once](../tests/test_sharing.py#L110) | ok | [F22](test-cases.md#f22) |
| <a id="e088"></a>E088 | SharingTests.[test_preview_only_link_cannot_download_original](../tests/test_sharing.py#L121) | ok | [F20](test-cases.md#f20)、[S12](test-cases.md#s12) |
| <a id="e089"></a>E089 | SharingTests.[test_preview_reencodes_image_without_metadata](../tests/test_sharing.py#L129) | ok | [F20](test-cases.md#f20)、[S15](test-cases.md#s15) |
| <a id="e090"></a>E090 | SharingTests.[test_preview_escapes_markup](../tests/test_sharing.py#L141) | ok | [S15](test-cases.md#s15) |
| <a id="e091"></a>E091 | SharingTests.[test_revoked_link_invalidates_existing_session](../tests/test_sharing.py#L149) | ok | [F23](test-cases.md#f23)、[S12](test-cases.md#s12) |
| <a id="e092"></a>E092 | SharingTests.[test_file_delete_invalidates_link](../tests/test_sharing.py#L156) | ok | [F23](test-cases.md#f23)、[S12](test-cases.md#s12) |
| <a id="e093"></a>E093 | SharingTests.[test_grant_is_not_shared_between_sessions](../tests/test_sharing.py#L162) | ok | [S12](test-cases.md#s12) |
| <a id="e094"></a>E094 | SharingTests.[test_owner_access_history_and_unauthorized_revoke](../tests/test_sharing.py#L167) | ok | [F24](test-cases.md#f24)、[S07](test-cases.md#s07) |
| <a id="e095"></a>E095 | SharingTests.[test_share_exchange_is_csrf_protected](../tests/test_sharing.py#L180) | ok | [S04](test-cases.md#s04) |
| <a id="e096"></a>E096 | SharingTests.[test_text_search_treats_punctuation_as_data](../tests/test_sharing.py#L185) | ok | [S03](test-cases.md#s03) |
| <a id="e097"></a>E097 | DownloadConcurrencyTests.[test_only_one_request_gets_last_available_download](../tests/test_sharing.py#L192) | ok | [S12](test-cases.md#s12) |

## test_security_boundaries.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e098"></a>E098 | SecurityBoundaryTests.[test_private_storage_rejects_both_overlap_directions](../tests/test_security_boundaries.py#L44) | ok | [S09](test-cases.md#s09) |
| <a id="e099"></a>E099 | SecurityBoundaryTests.[test_pixel_limit_prevents_publication](../tests/test_security_boundaries.py#L52) | ok | [S06](test-cases.md#s06) |
| <a id="e100"></a>E100 | SecurityBoundaryTests.[test_share_exchange_keeps_token_out_of_navigation](../tests/test_security_boundaries.py#L60) | ok | [S08](test-cases.md#s08) |
| <a id="e101"></a>E101 | SecurityBoundaryTests.[test_archive_member_and_size_limits](../tests/test_security_boundaries.py#L70) | ok | [S20](test-cases.md#s20) |
| <a id="e102"></a>E102 | SecurityBoundaryTests.[test_ocr_timeout_keeps_download_closed](../tests/test_security_boundaries.py#L84) | ok | [S20](test-cases.md#s20) |
| <a id="e103"></a>E103 | SecurityBoundaryTests.[test_confirmation_expires](../tests/test_security_boundaries.py#L95) | ok | [S21](test-cases.md#s21) |
| <a id="e104"></a>E104 | SecurityBoundaryTests.[test_staff_without_policy_permissions_cannot_review](../tests/test_security_boundaries.py#L107) | ok | [S22](test-cases.md#s22) |
| <a id="e105"></a>E105 | SecurityBoundaryTests.[test_review_wins_over_stale_scan](../tests/test_security_boundaries.py#L118) | ok | [S22](test-cases.md#s22) |

## test_delivery.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e106"></a>E106 | DeliveryTests.[test_requires_download_permission_and_specific_account](../tests/test_delivery.py#L56) | ok | [F43](test-cases.md#f43) |
| <a id="e107"></a>E107 | DeliveryTests.[test_normal_public_and_targeted_shares_do_not_create_receipts](../tests/test_delivery.py#L64) | ok | [F43](test-cases.md#f43) |
| <a id="e108"></a>E108 | DeliveryTests.[test_one_download_and_repeated_receipts_survive_revocation](../tests/test_delivery.py#L73) | ok | [F44](test-cases.md#f44) |
| <a id="e109"></a>E109 | DeliveryTests.[test_preview_and_premature_receipt_cannot_mark_delivery](../tests/test_delivery.py#L99) | ok | [S25](test-cases.md#s25) |
| <a id="e110"></a>E110 | DeliveryTests.[test_session_recipient_password_and_csrf_required](../tests/test_delivery.py#L106) | ok | [S25](test-cases.md#s25) |
| <a id="e111"></a>E111 | DeliveryTests.[test_snapshot_survives_rename_and_multiple_downloads](../tests/test_delivery.py#L126) | ok | [F43](test-cases.md#f43) |
| <a id="e112"></a>E112 | DeliveryTests.[test_changed_bytes_prevent_release_and_preview](../tests/test_delivery.py#L137) | ok | [S26](test-cases.md#s26) |
| <a id="e113"></a>E113 | DeliveryTests.[test_sensitive_confirmation_is_not_release](../tests/test_delivery.py#L146) | ok | [F44](test-cases.md#f44) |
| <a id="e114"></a>E114 | DeliveryTests.[test_recheck_digest_policy_and_expiry_before_receipt](../tests/test_delivery.py#L156) | ok | [S26](test-cases.md#s26) |
| <a id="e115"></a>E115 | DeliveryTests.[test_restore_does_not_reactivate_receipt](../tests/test_delivery.py#L169) | ok | [S26](test-cases.md#s26) |
| <a id="e116"></a>E116 | DeliveryTests.[test_revocation_blocks_first_receipt_after_download](../tests/test_delivery.py#L178) | ok | [S26](test-cases.md#s26) |
| <a id="e117"></a>E117 | DeliveryTests.[test_permanent_deletion_preserves_receipt](../tests/test_delivery.py#L186) | ok | [F44](test-cases.md#f44) |
| <a id="e118"></a>E118 | DeliveryTests.[test_failed_audit_rolls_back_receipt](../tests/test_delivery.py#L198) | ok | [S27](test-cases.md#s27) |
| <a id="e119"></a>E119 | ConcurrentDeliveryTests.[test_simultaneous_receipts_create_one_event](../tests/test_delivery.py#L209) | ok | [S27](test-cases.md#s27) |

## test_review_contracts.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e121"></a>E121 | ComponentTests.[test_text_budget_counts_only_actual_separators](../tests/test_review_contracts.py#L24) | ok | [S20](test-cases.md#s20) |
| <a id="e122"></a>E122 | ComponentTests.[test_over_budget_text_stops_extraction](../tests/test_review_contracts.py#L30) | ok | [S20](test-cases.md#s20) |
| <a id="e123"></a>E123 | ComponentTests.[test_scanner_reassembles_split_replies](../tests/test_review_contracts.py#L35) | ok | [S19](test-cases.md#s19) |
| <a id="e124"></a>E124 | ComponentTests.[test_scanner_incomplete_reply_is_an_error](../tests/test_review_contracts.py#L40) | ok | [S19](test-cases.md#s19) |
| <a id="e125"></a>E125 | ComponentTests.[test_audit_address_respects_proxy_configuration](../tests/test_review_contracts.py#L46) | ok | [S13](test-cases.md#s13) |
| <a id="e126"></a>E126 | ComponentTests.[test_session_retains_only_twenty_live_shares](../tests/test_review_contracts.py#L55) | ok | [S12](test-cases.md#s12) |
| <a id="e127"></a>E127 | ComponentTests.[test_share_expiry_caps_session_grant](../tests/test_review_contracts.py#L68) | ok | [S12](test-cases.md#s12) |
| <a id="e128"></a>E128 | PageContractTests.[test_personal_pages_forbid_storage](../tests/test_review_contracts.py#L84) | ok | [S08](test-cases.md#s08) |
| <a id="e129"></a>E129 | PageContractTests.[test_directory_query_count_is_independent_of_file_count](../tests/test_review_contracts.py#L94) | ok | [F32](test-cases.md#f32) |
| <a id="e130"></a>E130 | PageContractTests.[test_private_filename_is_rendered_as_text](../tests/test_review_contracts.py#L108) | ok | [S15](test-cases.md#s15) |

## test_architecture.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e131"></a>E131 | InspectionTests.[test_inspection_does_not_require_storage_or_database](../tests/test_architecture.py#L30) | ok | [S18](test-cases.md#s18) |
| <a id="e132"></a>E132 | InspectionTests.[test_engine_block_precedes_extraction](../tests/test_architecture.py#L38) | ok | [S19](test-cases.md#s19) |
| <a id="e133"></a>E133 | NavigationTests.[test_ancestor_queries_are_batched](../tests/test_architecture.py#L55) | ok | [F32](test-cases.md#f32) |
| <a id="e134"></a>E134 | NavigationTests.[test_inconsistent_parent_is_not_disclosed](../tests/test_architecture.py#L64) | ok | [S11](test-cases.md#s11) |
| <a id="e135"></a>E135 | NavigationTests.[test_move_only_lists_selected_page_and_preserves_post](../tests/test_architecture.py#L72) | ok | [F13](test-cases.md#f13) |
| <a id="e136"></a>E136 | NavigationTests.[test_move_rejects_foreign_or_invalid_target](../tests/test_architecture.py#L87) | ok | [S11](test-cases.md#s11) |
| <a id="e137"></a>E137 | NavigationTests.[test_missing_resource_is_a_domain_exception](../tests/test_architecture.py#L94) | ok | [S11](test-cases.md#s11) |
| <a id="e138"></a>E138 | NavigationTests.[test_each_denial_has_exactly_one_audit_record](../tests/test_architecture.py#L99) | ok | [S07](test-cases.md#s07) |
| <a id="e139"></a>E139 | DeliveryLockTests.[test_revocation_can_finish_during_fingerprint](../tests/test_architecture.py#L128) | ok | [S26](test-cases.md#s26) |
| <a id="e140"></a>E140 | DeliveryLockTests.[test_concurrent_delivery_downloads_share_one_allowance](../tests/test_architecture.py#L148) | ok | [S12](test-cases.md#s12) |
| <a id="e141"></a>E141 | DeliveryLockTests.[test_change_between_digest_and_release_is_rejected](../tests/test_architecture.py#L164) | ok | [S26](test-cases.md#s26) |
| <a id="e142"></a>E142 | DeliveryLockTests.[test_failed_audit_rolls_back_download_and_closes_handle](../tests/test_architecture.py#L179) | ok | [S27](test-cases.md#s27) |

## test_chinese_content.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e143"></a>E143 | ChinesePolicyTests.[test_bundled_categories_and_normalization](../tests/test_chinese_content.py#L42) | ok | [S18](test-cases.md#s18) |
| <a id="e144"></a>E144 | ChinesePolicyTests.[test_rule_override_and_local_exception](../tests/test_chinese_content.py#L52) | ok | [S18](test-cases.md#s18) |
| <a id="e145"></a>E145 | ChinesePolicyTests.[test_passport_formats_and_boundaries](../tests/test_chinese_content.py#L60) | ok | [S18](test-cases.md#s18) |
| <a id="e146"></a>E146 | ChinesePolicyTests.[test_addresses_and_landlines](../tests/test_chinese_content.py#L66) | ok | [S18](test-cases.md#s18) |
| <a id="e147"></a>E147 | ChinesePolicyTests.[test_dictionary_revision_changes_policy_key](../tests/test_chinese_content.py#L72) | ok | [S19](test-cases.md#s19) |
| <a id="e148"></a>E148 | PdfPageTests.[test_text_only_page_skips_ocr](../tests/test_chinese_content.py#L88) | ok | [F38](test-cases.md#f38) |
| <a id="e149"></a>E149 | PdfPageTests.[test_mixed_page_keeps_native_text_and_filters_duplicate_lines](../tests/test_chinese_content.py#L93) | ok | [F38](test-cases.md#f38) |
| <a id="e150"></a>E150 | PdfPageTests.[test_render_targets_only_requested_page_and_normalizes_chinese_spacing](../tests/test_chinese_content.py#L97) | ok | [F38](test-cases.md#f38) |
| <a id="e151"></a>E151 | PdfPageTests.[test_empty_result_or_disabled_ocr_cannot_clear_a_scan](../tests/test_chinese_content.py#L108) | ok | [S20](test-cases.md#s20) |
| <a id="e152"></a>E152 | PdfPageTests.[test_deadline_prevents_starting_another_process](../tests/test_chinese_content.py#L114) | ok | [S20](test-cases.md#s20) |
| <a id="e153"></a>E153 | ContentSharingTests.[test_recipient_required_and_no_original_text_in_findings](../tests/test_chinese_content.py#L129) | ok | [F40](test-cases.md#f40) |
| <a id="e154"></a>E154 | ContentSharingTests.[test_renderer_timeout_is_retried_and_access_stays_closed](../tests/test_chinese_content.py#L145) | ok | [S19](test-cases.md#s19) |

## test_branch_integration.py

| 编号 | 自动化方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e155"></a>E155 | BranchIntegrationTests.[test_root_upload_and_escaped_text](../tests/test_branch_integration.py#L35) | ok | 根目录上传与文本转义 |
| <a id="e156"></a>E156 | BranchIntegrationTests.[test_preview_rechecks_owner_and_state](../tests/test_branch_integration.py#L50) | ok | 预览所有权与检测状态 |
| <a id="e157"></a>E157 | BranchIntegrationTests.[test_image_preview_access_and_format](../tests/test_branch_integration.py#L61) | ok | 图片转码与隔离 |
| <a id="e158"></a>E158 | BranchIntegrationTests.[test_owner_activity_is_scoped_to_owned_links](../tests/test_branch_integration.py#L76) | ok | 分享动态按所有者过滤 |
| <a id="e159"></a>E159 | BranchIntegrationTests.[test_purge_confirmation_does_not_delete](../tests/test_branch_integration.py#L89) | ok | 永久删除确认与 CSRF |
| <a id="e160"></a>E160 | BranchIntegrationTests.[test_classic_share_request_replayed_through_new_form](../tests/test_branch_integration.py#L103) | ok | 跨入口重试 |
| <a id="e161"></a>E161 | BranchIntegrationTests.[test_unknown_recipient_and_mixed_fields_never_create_public_links](../tests/test_branch_integration.py#L118) | ok | 混合字段与未知接收人 |
| <a id="e162"></a>E162 | BranchIntegrationTests.[test_legacy_get_is_only_an_entry_and_last_download_ignores_denials](../tests/test_branch_integration.py#L129) | ok | 旧路径、最近放行与撤销 |
| <a id="e163"></a>E163 | BranchIntegrationTests.[test_registration_switch_applies_to_both_paths](../tests/test_branch_integration.py#L150) | ok | 统一关闭注册 |
| <a id="e164"></a>E164 | BranchIntegrationTests.[test_registration_and_upload_limits_shared_by_aliases](../tests/test_branch_integration.py#L158) | ok | 跨入口限流 |
| <a id="e165"></a>E165 | ShareRetryTests.[test_concurrent_creation_through_both_routes](../tests/test_branch_integration.py#L169) | ok | 并发创建去重 |
