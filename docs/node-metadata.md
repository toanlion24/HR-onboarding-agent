# Metadata của entity Neo4j

Metadata intrinsic nằm trên `HRGraphV2:Entity`, gồm `metadata_json`, `tags`,
`normalized_name` và các trường hiển thị. Alias gốc/alias dẫn xuất cũng lưu trong
Neo4j. Nguồn cấu hình có kiểm định là `data/documents/entity_metadata.json`.

Ví dụ:

```json
{
  "schema_version": 1,
  "normalized_name": "techscheme",
  "display_name_vi": "Hỗ trợ mua thiết bị công nghệ",
  "tags": ["benefits", "technology"]
}
```

Không đặt approval/version của tài liệu lên entity dùng chung. Các trường đó
thuộc Document/Chunk/Fact; validator sẽ từ chối chúng trong entity manifest.

```sh
python -m scripts.update_node_metadata
python -m scripts.update_node_metadata --apply
```

Lệnh đầu chỉ preview. Khi apply, script tạo backup trước, cập nhật metadata/alias
trong Neo4j và tăng generation để catalog tìm kiếm được làm mới. Không cần gọi
LLM hoặc re-index toàn bộ tài liệu chỉ để cập nhật metadata entity.
