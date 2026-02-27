# update-and-build.ps1
cd $PSScriptRoot

.\.venv\Scripts\activate

pip install -U pip
pip install -U -r requirements.txt

# 생성된 스펙 파일을 사용해 빌드 (ffmpeg/yt_dlp/discord/nacl 포함)
py -m PyInstaller --noconfirm "신창섭 봇.spec"

# dist 폴더로 설정/플레이리스트 파일 자동 복사
$distDir = Join-Path $PSScriptRoot "dist\신창섭 봇"
if (Test-Path $distDir) {
    if (Test-Path ".env") {
        Copy-Item ".env" $distDir -Force
    }
    if (Test-Path "플레이리스트.txt") {
        Copy-Item "플레이리스트.txt" $distDir -Force
    }
    if (Test-Path "README.txt") {
        Copy-Item "README.txt" $distDir -Force
    }
}
