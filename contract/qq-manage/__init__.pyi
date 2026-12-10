from typing import Protocol

class QQManageProtocol(Protocol):
    """使用 binding 指定的机器人管理菜单、指令面板、互动应答和图片素材。"""

    async def me(self, binding: dict, *, extra: dict | None = None) -> dict:
        """查询绑定机器人的资料，保留分享链接等原始字段。"""
        ...

    async def interaction_ack(
        self,
        binding: dict,
        interaction_id: str,
        code: int = 0,
        *,
        extra: dict | None = None,
    ) -> dict:
        """按 code 应答互动回调，同一 interaction_id 只能应答一次。"""
        ...

    async def menu_get(self, binding: dict, *, extra: dict | None = None) -> dict:
        """查询机器人的自定义菜单。"""
        ...

    async def menu_put(
        self, binding: dict, items: list[dict], *, extra: dict | None = None
    ) -> dict:
        """用 items 全量替换机器人的自定义菜单。"""
        ...

    async def panel_list(
        self,
        binding: dict,
        scope: str,
        *,
        cursor: str = "",
        limit: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按场景和游标分页查询指令面板。"""
        ...

    async def panel_create(
        self,
        binding: dict,
        scope: str,
        panel: dict,
        *,
        target_type: str | None = None,
        user_openids: list[str] | None = None,
        group_openids: list[str] | None = None,
        extra: dict | None = None,
    ) -> dict:
        """为指定场景创建指令面板，可指定关联用户或群。"""
        ...

    async def panel_get(
        self, binding: dict, panel_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询指令面板的内容及关联对象。"""
        ...

    async def panel_update(
        self, binding: dict, panel_id: str, panel: dict, *, extra: dict | None = None
    ) -> dict:
        """覆盖指令面板的内容与备注，保留已有的关联对象。"""
        ...

    async def panel_delete(
        self, binding: dict, panel_id: str, *, extra: dict | None = None
    ) -> dict:
        """删除指定的指令面板。"""
        ...

    async def panel_target(
        self,
        binding: dict,
        panel_id: str,
        op: str,
        *,
        user_openids: list[str] | None = None,
        group_openids: list[str] | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按 add 或 del 增删指令面板关联的用户或群。"""
        ...

    async def material_prepare(
        self,
        binding: dict,
        file_name: str,
        file_size: int,
        content_type: str,
        md5: str,
        sha1: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """申请上传素材图片，返回 upload_id 和预签名 PUT URL。"""
        ...

    async def material_complete(
        self, binding: dict, upload_id: str, md5: str, *, extra: dict | None = None
    ) -> dict:
        """确认素材上传完成，返回 image_id 和素材引用。"""
        ...

    async def material_list(
        self, binding: dict, *, cursor: str = "", extra: dict | None = None
    ) -> dict:
        """按上传时间倒序分页查询仍有效的素材图片。"""
        ...

    async def material_delete(
        self, binding: dict, image_id: str, *, extra: dict | None = None
    ) -> dict:
        """删除素材图片并释放配额，不影响已经发送的消息。"""
        ...

    async def material_upload(self, binding: dict, source: str | list[str]) -> dict:
        """用本地图片路径、base64 或其候选列表上传素材，返回图片 ID 和引用。"""
        ...
