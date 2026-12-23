# thumbnail-mcp-benant

블로그/유튜브 썸네일을 로컬에서 생성하는 MCP 서버입니다.
thumbnail-easy.com의 기능(템플릿, `*별표*` 강조, 긴 제목 자동 축소, 크기 프리셋)을
참고해 Python Pillow로 새로 구현했습니다. 사진은 로컬에서만 처리되고 어디에도 올라가지 않습니다.

의존성은 **Pillow 하나**뿐입니다. 별도 MCP SDK 설치 없이 stdio JSON-RPC로 동작합니다.

## 설치

```bash
pip install thumbnail-mcp-benant
# 또는 설치 없이 uvx로 바로 실행
uvx thumbnail-mcp-benant
```

## 도구

| 도구 | 설명 |
|---|---|
| `make_thumbnail` | 썸네일 PNG 생성 |
| `list_templates` | 템플릿 목록 |
| `list_sizes` | 크기 목록 |

`make_thumbnail` 인자:

- `title` (필수) — `*강조*` 표기 가능, `\n` 줄바꿈 가능. 길면 글자가 자동으로 작아짐
- `subtitle` — 부제목 (선택)
- `image_path` — 사진 경로 (선택). photo는 배경, card는 상단 사진, handwriting은 폴라로이드, color는 은은한 배경
- `template` — `photo`(사진 위 글, 어두운 오버레이) / `color`(색 배경) / `card`(카드·프레임) / `handwriting`(손글씨 감성, 형광펜 강조)
- `size` — `square` 1080×1080 · `blog` 1600×900 · `youtube` 1280×720 · `portrait` 1080×1350 · `story` 1080×1920, 또는 `"1080x1080"` 직접 지정
- `output_path` — 저장 경로 (기본 `./thumbnail.png`)
- `bg_color`, `accent_color` — hex 색상 (선택)
- `focal_x`, `focal_y` — 사진 초점 0~1 (선택, 기본 중앙)

## MCP 클라이언트 등록

### Muse

```bash
Muse mcp add thumbnail -- uvx thumbnail-mcp-benant
```

### Muse / Cursor 등 (설정 파일)

```json
{
  "mcpServers": {
    "thumbnail": {
      "command": "uvx",
      "args": ["thumbnail-mcp-benant"]
    }
  }
}
```

pip로 설치했다면 `command`를 `thumbnail-mcp-benant`, `args`를 `[]`로 바꾸세요.
저장소를 clone해서 쓰는 경우 `python3 server.py`로도 실행됩니다.

## CLI로 직접 사용

```bash
thumbnail-mcp-benant --title "AI 도구 *293개* 한눈에 보기" \
  --subtitle "aitoolscan.com" --template photo --size youtube \
  --image photo.jpg -o thumb.png
```

## 폰트

OFL(무료 공개) 폰트를 사용합니다: Black Han Sans(제목),
Jua(카드 제목), Gaegu(손글씨), Noto Sans KR(부제목).
PyPI 패키지에는 폰트가 포함돼 있어 오프라인에서도 동작합니다.
저장소를 clone해서 폰트 파일이 없는 경우, 첫 실행 때 공식
[google/fonts](https://github.com/google/fonts) 저장소에서 같은 폰트를
한 번 내려받아 `~/.cache/thumbnail-mcp-benant/fonts/`에 캐시합니다.
자동 다운로드를 끄려면 환경변수 `THUMBNAIL_MCP_NO_FONT_DOWNLOAD=1`을
설정하세요 (이 경우 시스템 폰트로 대체됩니다).
자세한 고지는 [FONTS.md](FONTS.md)와 `thumbnail_mcp/fonts/OFL.txt` 참고.
썸네일 이미지로 상업용 블로그/유튜브에 써도 됩니다.

## 라이선스

코드는 MIT([LICENSE](LICENSE)). 번들 폰트는 SIL Open Font License 1.1이며
MIT 라이선스 적용 대상이 아닙니다.
