# 공개 절차 (메모)

## 1. GitHub 공개 저장소

Muse GitHub App으로는 저장소 생성이 안 됩니다 (403 Resource not accessible
by integration). Han이 직접 만들어야 합니다.

1. https://github.com/new 에서 저장소 생성
   - 이름: `thumbnail-mcp-benant`, 공개(Public)
   - README/라이선스 초기화 체크 해제 (빈 저장소)
2. Muse GitHub App 설정에서 새 저장소 `benant/thumbnail-mcp-benant` 선택
3. 스캐니에게 "thumbnail-mcp-benant 저장소 만들었어"라고 말하면 텍스트 파일 푸시

스냅샷 푸시는 텍스트 파일만 되지만, 이제 폰트·샘플 수동 업로드가
필요 없습니다. 폰트 TTF는 `.gitignore` 대상이고, git clone 설치 시
첫 실행 때 google/fonts 공식 저장소에서 자동 다운로드됩니다
(2026-12-23 검증). PyPI 패키지에는 폰트가 번들됩니다. 샘플 PNG도
저장소에 올리지 않습니다.

푸시할 파일:

```
README.md  LICENSE  FONTS.md  PUBLISHING.md  pyproject.toml  MANIFEST.in
.gitignore  requirements.txt  server.py
.github/workflows/publish.yml
thumbnail_mcp/__init__.py  thumbnail_mcp/server.py  thumbnail_mcp/thumbnail.py
thumbnail_mcp/fonts/OFL.txt
```

`dist/`(빌드 산출물)는 푸시하지 않습니다.

## 2. PyPI 배포

이름 `thumbnail-mcp-benant`는 2026-12-23 확인 시 PyPI에 없습니다(404).

토큰 없이 GitHub Actions로 배포합니다 (Trusted Publishing, OIDC).
워크플로는 `.github/workflows/publish.yml`에 준비돼 있고, 폰트 TTF가
gitignore 대상이라 CI 빌드 전에 google/fonts에서 폰트를 내려받아
휠에 번들합니다 (안 그러면 폰트 없는 패키지가 올라갑니다.
2026-12-23 폰트 없는 빌드로 실제 확인). 휠에 폰트 5개가 없으면
워크플로가 실패하도록 검사도 넣었습니다.

1. https://pypi.org 계정 생성 + 이메일 인증 + 2단계 인증
2. PyPI 계정 설정 → Publishing → "Add a new pending publisher"에 입력:
   - PyPI Project Name: `thumbnail-mcp-benant`
   - Owner: `benant`, Repository name: `thumbnail-mcp-benant`
   - Workflow name: `publish.yml`, Environment name: `pypi`
3. GitHub 저장소에 파일이 푸시된 뒤, 저장소 Actions 탭에서
   "Publish to PyPI" 워크플로를 수동 실행(Run workflow)하거나
   릴리스를 발행하면 자동으로 올라갑니다.

로컬 빌드 산출물 `dist/thumbnail_mcp_benant-0.1.0.tar.gz`,
`dist/thumbnail_mcp_benant-0.1.0-py3-none-any.whl`은 이미 만들어져 있고
twine check 통과, 깨끗한 venv 설치 후 `thumbnail-mcp-benant` 명령 실행까지
검증했습니다. 토큰 방식(twine upload)도 가능하지만 토큰 발급·보관이
필요해 위 방식을 권장합니다.

## 공개 후

- README의 설치 안내(`pip install thumbnail-mcp-benant`, `uvx thumbnail-mcp-benant`)가
  실제로 동작하는지 확인
- MCP 레지스트리(Smithery, mcp.so 등) 등록은 선택
