# 自动化测试执行索引

2026-12-27 在独立 MySQL 8.0.46 实例上运行课程提交包的 223 项测试，全部通过。方法名链接至源码。故障注入用例按最终断言判定。

[逐项用例](test-cases.md) · [回归报告](test-report.md)

## test_accounts.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e001"></a>E001 | AccountTests.[test_registration_stores_a_password_hash](../tests/test_accounts.py#L26) | ok | [F01](test-cases.md#f01) |
| <a id="e002"></a>E002 | AccountTests.[test_correct_login_rotates_session_and_records_audit](../tests/test_accounts.py#L74) | ok | [F02](test-cases.md#f02)、[S02](test-cases.md#s02) |
| <a id="e003"></a>E003 | AccountTests.[test_bad_login_records_denial](../tests/test_accounts.py#L84) | ok | [F03](test-cases.md#f03)、[S01](test-cases.md#s01) |
| <a id="e004"></a>E004 | AccountTests.[test_logout_requires_post_and_clears_session](../tests/test_accounts.py#L92) | ok | [F04](test-cases.md#f04)、[S02](test-cases.md#s02) |
| <a id="e005"></a>E005 | AccountTests.[test_password_update_preserves_current_session](../tests/test_accounts.py#L99) | ok | [F05](test-cases.md#f05) |
| <a id="e006"></a>E006 | AccountTests.[test_profile_updates_current_user](../tests/test_accounts.py#L114) | ok | [F06](test-cases.md#f06) |
| <a id="e007"></a>E007 | AccountTests.[test_login_limit_is_shared_between_clients](../tests/test_accounts.py#L122) | ok | [S01](test-cases.md#s01) |
| <a id="e008"></a>E008 | AccountTests.[test_csrf_blocks_profile_changes](../tests/test_accounts.py#L132) | ok | [S04](test-cases.md#s04) |
| <a id="e009"></a>E009 | AccountTests.[test_secure_session_cookie_attributes](../tests/test_accounts.py#L138) | ok | [S02](test-cases.md#s02) |
| <a id="e010"></a>E010 | AccountTests.[test_audit_history_requires_permission](../tests/test_accounts.py#L147) | ok | [F24](test-cases.md#f24)、[S07](test-cases.md#s07) |
| <a id="e011"></a>E011 | AccountTests.[test_proxy_ip_is_used_in_audit](../tests/test_accounts.py#L155) | ok | [S13](test-cases.md#s13) |

## test_content_safety.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e012"></a>E012 | ContentTests.[test_unicode_rules_and_exception](../tests/test_content_safety.py#L69) | ok | [S18](test-cases.md#s18) |
| <a id="e013"></a>E013 | ContentTests.[test_dlp_without_matched_values](../tests/test_content_safety.py#L105) | ok | [F40](test-cases.md#f40)、[S18](test-cases.md#s18) |
| <a id="e014"></a>E014 | ContentTests.[test_digest_block_and_owner_scope](../tests/test_content_safety.py#L119) | ok | [F39](test-cases.md#f39)、[S11](test-cases.md#s11)、[S18](test-cases.md#s18) |
| <a id="e015"></a>E015 | ContentTests.[test_old_share_is_stopped_by_policy_change_and_quarantine](../tests/test_content_safety.py#L135) | ok | [S19](test-cases.md#s19) |
| <a id="e016"></a>E016 | ContentTests.[test_download_confirmation_is_bound_to_file_and_session](../tests/test_content_safety.py#L150) | ok | [S21](test-cases.md#s21) |
| <a id="e017"></a>E017 | ContentTests.[test_executable_confirmation_before_counting](../tests/test_content_safety.py#L163) | ok | [F40](test-cases.md#f40)、[S21](test-cases.md#s21) |
| <a id="e018"></a>E018 | ContentTests.[test_failure_retry_and_malware](../tests/test_content_safety.py#L187) | ok | [S19](test-cases.md#s19) |
| <a id="e019"></a>E019 | ContentTests.[test_legacy_backfill_and_integrity](../tests/test_content_safety.py#L199) | ok | [F39](test-cases.md#f39)、[S19](test-cases.md#s19) |
| <a id="e020"></a>E020 | ContentTests.[test_pending_quota_and_retry](../tests/test_content_safety.py#L211) | ok | [S19](test-cases.md#s19) |
| <a id="e021"></a>E021 | ContentTests.[test_reuse_requires_matching_engine_and_owner](../tests/test_content_safety.py#L227) | ok | [S19](test-cases.md#s19) |
| <a id="e022"></a>E022 | ContentTests.[test_pdf_text](../tests/test_content_safety.py#L235) | ok | [F38](test-cases.md#f38) |
| <a id="e023"></a>E023 | ContentTests.[test_archive_and_office_text](../tests/test_content_safety.py#L240) | ok | [F38](test-cases.md#f38)、[S20](test-cases.md#s20) |
| <a id="e024"></a>E024 | ContentTests.[test_image_ocr](../tests/test_content_safety.py#L287) | ok | [F38](test-cases.md#f38)、[S18](test-cases.md#s18) |
| <a id="e025"></a>E025 | ContentTests.[test_admin_import_and_review](../tests/test_content_safety.py#L295) | ok | [F41](test-cases.md#f41)、[S22](test-cases.md#s22) |

## test_drive.py

| 编号 | 测试类与方法 | 结果 | 对应用例 |
| --- | --- | --- | --- |
| <a id="e026"></a>E026 | DriveTests.[test_create_folder_in_root_and_reject_duplicate](../tests/test_drive.py#L83) | ok | [F07](test-cases.md#f07) |
| <a id="e027"></a>E027 | DriveTests.[test_delete_empty_folder_and_protect_root](../tests/test_drive.py#L89) | ok | [F08](test-cases.md#f08) |
| <a id="e028"></a>E028 | DriveTests.[test_nonempty_folder_is_preserved](../tests/test_drive.py#L96) | ok | [F09](test-cases.md#f09) |
| <a id="e029"></a>E029 | DriveTests.[test_upload_records_size_type_and_quota](../tests/test_drive.py#L102) | ok | [F10](test-cases.md#f10)、[S06](test-cases.md#s06) |
| <a id="e030"></a>E030 | DriveTests.[test_owner_downloads_as_attachment](../tests/test_drive.py#L174) | ok | [F11](test-cases.md#f11)、[S15](test-cases.md#s15) |
| <a id="e031"></a>E031 | DriveTests.[test_rename_keeps_private_key](../tests/test_drive.py#L181) | ok | [F12](test-cases.md#f12)、[S05](test-cases.md#s05) |
| <a id="e032"></a>E032 | DriveTests.[test_move_to_owned_folder](../tests/test_drive.py#L190) | ok | [F13](test-cases.md#f13) |
| <a id="e033"></a>E033 | DriveTests.[test_search_contains_owned_file_metadata](../tests/test_drive.py#L198) | ok | [F14](test-cases.md#f14) |
| <a id="e034"></a>E034 | DriveTests.[test_quota_rejects_upload](../tests/test_drive.py#L205) | ok | [F15](test-cases.md#f15)、[S10](test-cases.md#s10) |
| <a id="e035"></a>E035 | DriveTests.[test_delete_reclaims_quota_and_preserves_audit](../tests/test_drive.py#L211) | ok | [F16](test-cases.md#f16)、[S07](test-cases.md#s07) |
| <a id="e036"></a>E036 | DriveTests.[test_cleanup_failure_is_retryable_once](../tests/test_drive.py#L222) | ok | [F16](test-cases.md#f16)、[S10](test-cases.md#s10) |
| <a id="e037"></a>E037 | DriveTests.[test_other_user_cannot_list_or_read_private_file](../tests/test_drive.py#L234) | ok | [S09](test-cases.md#s09)、[S11](test-cases.md#s11) |
| <a id="e038"></a>E038 | DriveTests.[test_move_rejects_foreign_folder](../tests/test_drive.py#L243) | ok | [S11](test-cases.md#s11) |
| <a id="e039"></a>E039 | DriveTests.[test_unexpected_file_format_is_rejected](../tests/test_drive.py#L252) | ok | [S06](test-cases.md#s06) |
| <a id="e040"></a>E040 | DriveTests.[test_large_body_is_rejected_before_publishing](../tests/test_drive.py#L258) | ok | [S10](test-cases.md#s10) |
| <a id="e041"></a>E041 | DriveTests.[test_display_name_must_be_a_single_name](../tests/test_drive.py#L262) | ok | [S05](test-cases.md#s05) |
| <a id="e042"></a>E042 | DriveTests.[test_display_name_does_not_determine_path](../tests/test_drive.py#L266) | ok | [S05](test-cases.md#s05) |
| <a id="e043"></a>E043 | QuotaConcurrencyTests.[test_two_concurrent_uploads_cannot_exceed_quota](../tests/test_drive.py#L367) | ok | [S10](test-cases.md#s10) |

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
| <a id="e079"></a>E079 | OperationsTests.[test_audit_operator_can_read_but_cannot_edit_or_manage_users](../tests/test_ported_features.py#L260) | ok | [F30](test-cases.md#f30)、[S07](test-cases.md#s07) |
| <a id="e080"></a>E080 | OperationsTests.[test_superuser_creates_user_and_audit_event](../tests/test_ported_features.py#L269) | ok | [F30](test-cases.md#f30) |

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
| <a id="e107"></a>E107 | DeliveryTests.[test_normal_public_and_targeted_shares_do_not_create_receipts](../tests/test_delivery.py#L72) | ok | [F43](test-cases.md#f43) |
| <a id="e108"></a>E108 | DeliveryTests.[test_one_download_and_repeated_receipts_survive_revocation](../tests/test_delivery.py#L81) | ok | [F44](test-cases.md#f44) |
| <a id="e109"></a>E109 | DeliveryTests.[test_preview_and_premature_receipt_cannot_mark_delivery](../tests/test_delivery.py#L107) | ok | [S25](test-cases.md#s25) |
| <a id="e110"></a>E110 | DeliveryTests.[test_session_recipient_password_and_csrf_required](../tests/test_delivery.py#L114) | ok | [S25](test-cases.md#s25) |
| <a id="e111"></a>E111 | DeliveryTests.[test_snapshot_survives_rename_and_multiple_downloads](../tests/test_delivery.py#L134) | ok | [F43](test-cases.md#f43) |
| <a id="e112"></a>E112 | DeliveryTests.[test_changed_bytes_prevent_release_and_preview](../tests/test_delivery.py#L145) | ok | [S26](test-cases.md#s26) |
| <a id="e113"></a>E113 | DeliveryTests.[test_sensitive_confirmation_is_not_release](../tests/test_delivery.py#L154) | ok | [F44](test-cases.md#f44) |
| <a id="e114"></a>E114 | DeliveryTests.[test_recheck_digest_policy_and_expiry_before_receipt](../tests/test_delivery.py#L164) | ok | [S26](test-cases.md#s26) |
| <a id="e115"></a>E115 | DeliveryTests.[test_restore_does_not_reactivate_receipt](../tests/test_delivery.py#L177) | ok | [S26](test-cases.md#s26) |
| <a id="e116"></a>E116 | DeliveryTests.[test_revocation_blocks_first_receipt_after_download](../tests/test_delivery.py#L186) | ok | [S26](test-cases.md#s26) |
| <a id="e117"></a>E117 | DeliveryTests.[test_permanent_deletion_preserves_receipt](../tests/test_delivery.py#L194) | ok | [F44](test-cases.md#f44) |
| <a id="e118"></a>E118 | DeliveryTests.[test_failed_audit_rolls_back_receipt](../tests/test_delivery.py#L206) | ok | [S27](test-cases.md#s27) |
| <a id="e119"></a>E119 | ConcurrentDeliveryTests.[test_simultaneous_receipts_create_one_event](../tests/test_delivery.py#L217) | ok | [S27](test-cases.md#s27) |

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
| <a id="e164"></a>E164 | BranchIntegrationTests.[test_registration_and_upload_limits_shared_by_aliases](../tests/test_branch_integration.py#L170) | ok | 跨入口限流 |
| <a id="e165"></a>E165 | ShareRetryTests.[test_concurrent_creation_through_both_routes](../tests/test_branch_integration.py#L181) | ok | 并发创建去重 |

## test_accounts.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e166"></a>E166 | AccountTests.[test_repeated_base_names_and_suffix_collisions](../tests/test_accounts.py#L42) | ok | 同名注册与后缀冲突重试 |
| <a id="e167"></a>E167 | AccountTests.[test_password_character_policy](../tests/test_accounts.py#L52) | ok | 密码字符范围及四类必选字符 |
| <a id="e168"></a>E168 | AccountTests.[test_change_rejects_disallowed_symbol_and_preserves_password](../tests/test_accounts.py#L64) | ok | 改密失败时保留旧密码 |
| <a id="e169"></a>E169 | RegistrationConcurrencyTests.[test_two_users_claiming_the_same_suffix](../tests/test_accounts.py#L162) | ok | 并发注册争用相同后缀 |

## test_content_safety.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e170"></a>E170 | ContentTests.[test_extension_only_name_still_gets_extension_policy](../tests/test_content_safety.py#L83) | ok | 仅有扩展名时仍执行类型检查 |
| <a id="e171"></a>E171 | ContentTests.[test_windows_filename_check_is_separate_from_upload_moderation](../tests/test_content_safety.py#L90) | ok | 区分文件名合法性与内容审核 |
| <a id="e172"></a>E172 | ContentTests.[test_pptx_uses_scan_and_checks_slide_text](../tests/test_content_safety.py#L252) | ok | 提取并检查幻灯片文字 |
| <a id="e173"></a>E173 | ContentTests.[test_clean_pptx_can_be_downloaded_as_an_attachment](../tests/test_content_safety.py#L267) | ok | 安全的演示文稿允许下载 |
| <a id="e174"></a>E174 | ContentTests.[test_pptx_rejects_archive_without_presentation_part](../tests/test_content_safety.py#L279) | ok | 拒绝缺失演示文稿主体的压缩包 |

## test_delivery.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e175"></a>E175 | DeliveryTests.[test_receipt_keeps_long_original_name_after_rename](../tests/test_delivery.py#L64) | ok | 交付单在改名后保留原始长文件名 |

## test_drive.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e176"></a>E176 | DriveTests.[test_project_files_are_offered_by_picker_and_uploaded_as_utf8_text](../tests/test_drive.py#L51) | ok | 按 UTF-8 上传项目文件 |
| <a id="e177"></a>E177 | DriveTests.[test_project_upload_rejects_invalid_text_and_unsupported_format](../tests/test_drive.py#L76) | ok | 拒绝无效文本和不支持的格式 |
| <a id="e178"></a>E178 | DriveTests.[test_batch_upload_images_and_video](../tests/test_drive.py#L112) | ok | 批量上传图片和视频 |
| <a id="e179"></a>E179 | DriveTests.[test_batch_reports_each_failure_and_continues_on_legacy_route](../tests/test_drive.py#L137) | ok | 旧入口逐项报告失败并继续处理 |
| <a id="e180"></a>E180 | DriveTests.[test_request_limit_rejects_whole_batch_before_publication](../tests/test_drive.py#L151) | ok | 整批超出字节限制时不保存文件 |
| <a id="e181"></a>E181 | DriveTests.[test_too_many_files_rejected_before_publication](../tests/test_drive.py#L157) | ok | 文件数超限时整批拒绝 |
| <a id="e182"></a>E182 | DriveTests.[test_each_batch_item_respects_remaining_quota](../tests/test_drive.py#L163) | ok | 逐项检查剩余配额 |
| <a id="e183"></a>E183 | DriveTests.[test_fullwidth_punctuation_survives_upload_download_and_rename](../tests/test_drive.py#L273) | ok | 上传、下载和改名保留全角标点 |
| <a id="e184"></a>E184 | DriveTests.[test_windows_rules_apply_to_upload_and_folder_creation](../tests/test_drive.py#L293) | ok | 上传和新建目录使用相同命名规则 |
| <a id="e185"></a>E185 | DriveTests.[test_batch_preserves_original_names_in_db_and_attachment](../tests/test_drive.py#L306) | ok | 数据库和下载附件保留批量上传时的名称 |
| <a id="e186"></a>E186 | DriveTests.[test_upload_rejects_overlong_windows_names_without_truncation](../tests/test_drive.py#L323) | ok | 拒绝超长名称且不截断 |
| <a id="e187"></a>E187 | DriveTests.[test_distinct_windows_names_can_coexist_but_case_variants_cannot](../tests/test_drive.py#L334) | ok | 区分合法异名与大小写冲突 |
| <a id="e188"></a>E188 | DriveTests.[test_long_names_can_be_created_and_renamed](../tests/test_drive.py#L342) | ok | 长文件名的创建与重命名 |
| <a id="e189"></a>E189 | DriveTests.[test_restore_keeps_legacy_device_display_name](../tests/test_drive.py#L354) | ok | 恢复时保留历史设备名 |

## test_drive_workflow.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e190"></a>E190 | DriveWorkflowTests.[test_scan_controls_use_effective_state_and_only_owned_files](../tests/test_drive_workflow.py#L37) | ok | 扫描权限与文件归属 |
| <a id="e191"></a>E191 | DriveWorkflowTests.[test_upload_results_and_rejected_operations_are_audited](../tests/test_drive_workflow.py#L58) | ok | 逐项上传反馈与拒绝操作审计 |
| <a id="e192"></a>E192 | DriveWorkflowTests.[test_folder_file_collisions_in_both_directions_and_restore](../tests/test_drive_workflow.py#L80) | ok | 文件和目录双向重名及恢复冲突 |
| <a id="e193"></a>E193 | DriveWorkflowTests.[test_batch_move_is_atomic_and_trash_invalidates_links](../tests/test_drive_workflow.py#L100) | ok | 批量移动的原子性与回收后链接失效 |
| <a id="e194"></a>E194 | DriveWorkflowTests.[test_invalid_batch_cannot_remove_any_file](../tests/test_drive_workflow.py#L122) | ok | 无效批次不得移除文件 |
| <a id="e195"></a>E195 | DriveWorkflowTests.[test_delivery_visit_requires_success_and_history_distinguishes_view_only](../tests/test_drive_workflow.py#L131) | ok | 访问状态与仅查看链接的展示 |
| <a id="e196"></a>E196 | DirectoryRaceTests.[test_folder_and_file_cannot_claim_same_name_concurrently](../tests/test_drive_workflow.py#L151) | ok | 并发创建同名文件和目录 |

## test_game.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e197"></a>E197 | RunnerTests.[test_page_static_urls_and_access_boundaries](../tests/test_game.py#L62) | ok | 游戏页面、静态资源与访问边界 |
| <a id="e198"></a>E198 | RunnerTests.[test_server_scores_path_and_settles_only_once](../tests/test_game.py#L75) | ok | 服务端重算得分且只结算一次 |
| <a id="e199"></a>E199 | RunnerTests.[test_reject_wrong_owner_impossible_moves_and_fast_finish](../tests/test_game.py#L96) | ok | 拒绝越权结算、无效动作和异常完赛时间 |
| <a id="e200"></a>E200 | RunnerTests.[test_exchange_rate_remainders_and_request_replay](../tests/test_game.py#L118) | ok | 兑换比例、余数与重复请求 |
| <a id="e201"></a>E201 | RunnerTests.[test_exchange_can_be_disabled_without_touching_the_wallet](../tests/test_game.py#L129) | ok | 关闭兑换后余额不变 |
| <a id="e202"></a>E202 | RunnerTests.[test_daily_exchange_cap_preserves_coins](../tests/test_game.py#L138) | ok | 每日兑换上限与金币保留 |
| <a id="e203"></a>E203 | RunnerTests.[test_purchase_inventory_and_start](../tests/test_game.py#L149) | ok | 购买道具、库存与开局 |
| <a id="e204"></a>E204 | RunnerTests.[test_both_items_change_replayed_results](../tests/test_game.py#L165) | ok | 道具对回放结果的影响 |
| <a id="e205"></a>E205 | RunnerTests.[test_ranked_accepts_two_same_direction_steps_in_both_directions](../tests/test_game.py#L174) | ok | 双向连续变道 |
| <a id="e206"></a>E206 | RunnerTests.[test_full_new_course_fits_settlement_and_keeps_score_scale](https://github.com/ClearRain0015/Personal-cloud-disk-and-file-sharing/blob/405ada24b52e182a320628f38b6ed27f69e4b2df/tests/test_game.py#L170) | ok | 完整赛道的结算与计分 |
| <a id="e207"></a>E207 | RunnerTests.[test_ranked_course_replays_jump_duck_and_shield](../tests/test_game.py#L286) | ok | 跳跃、下蹲与护盾回放 |
| <a id="e208"></a>E208 | RunnerTests.[test_ranked_magnet_collects_only_existing_bundles_before_expiry](../tests/test_game.py#L301) | ok | 磁铁有效期与可收集金币 |
| <a id="e209"></a>E209 | RunnerTests.[test_v2_in_progress_run_keeps_v2_cadence_and_single_coin_rows](../tests/test_game.py#L317) | ok | 旧版赛道节奏与金币分布 |
| <a id="e210"></a>E210 | RunnerTests.[test_old_in_progress_run_is_still_settled_using_old_rules](../tests/test_game.py#L327) | ok | 未结束的旧局沿用原规则 |
| <a id="e211"></a>E211 | RunnerTests.[test_course_requires_choices_and_magnet_only_collects_existing_coins](../tests/test_game.py#L335) | ok | 赛道选择与磁铁拾取范围 |
| <a id="e212"></a>E212 | RunnerTests.[test_rank_by_best_score_then_earliest_and_hide_disabled](../tests/test_game.py#L352) | ok | 排名、同分排序与停用账号 |
| <a id="e213"></a>E213 | PointsUpgradeTests.[test_existing_checkin_and_storage_redemption_survive_upgrade](../tests/test_game.py#L366) | ok | 升级后保留签到与容量兑换 |

## test_runner.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e214"></a>E214 | RunnerPageTests.[test_guest_must_log_in](../tests/test_runner.py#L12) | ok | 游客访问需要登录 |
| <a id="e215"></a>E215 | RunnerPageTests.[test_member_can_open_runner_from_drive_and_return](../tests/test_runner.py#L16) | ok | 网盘与游戏页面往返 |
| <a id="e216"></a>E216 | RunnerAssetTests.[test_dependencies_are_available_to_collectstatic](../tests/test_runner.py#L35) | ok | 静态资源收集依赖 |
| <a id="e217"></a>E217 | RunnerAssetTests.[test_runner_model_is_a_complete_glb](../tests/test_runner.py#L49) | ok | GLB 模型完整性 |

## test_windows_name_migration.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e218"></a>E218 | WindowsNameMigrationTests.[test_existing_records_are_rekeyed_without_changing_names_or_objects](../tests/test_windows_name_migration.py#L22) | ok | 名称键迁移不改变原名和存储对象 |

## test_windows_names.py（补充验证）

| 编号 | 测试类与方法 | 结果 | 验证内容 |
| --- | --- | --- | --- |
| <a id="e219"></a>E219 | WindowsNameTests.[test_preserves_legal_names](../tests/test_windows_names.py#L8) | ok | 保留合法文件名 |
| <a id="e220"></a>E220 | WindowsNameTests.[test_rejects_windows_forbidden_ascii_characters_and_controls](../tests/test_windows_names.py#L17) | ok | 禁止的 ASCII 字符与控制字符 |
| <a id="e221"></a>E221 | WindowsNameTests.[test_rejects_empty_reserved_and_ascii_endings](../tests/test_windows_names.py#L23) | ok | 拒绝空名、保留名和非法结尾 |
| <a id="e222"></a>E222 | WindowsNameTests.[test_uses_utf16_length_including_extension](../tests/test_windows_names.py#L28) | ok | 含扩展名的 UTF-16 长度 |
| <a id="e223"></a>E223 | WindowsNameTests.[test_duplicate_keys_match_the_reference_ntfs_volume](../tests/test_windows_names.py#L35) | ok | 重名键与参考 NTFS 卷一致 |
