**繁體中文** | [English](README.en.md)

<p align="center">
  <img src="docs/images/ez100pu-reader-banner.jpg" alt="Castles EZ100PU smart-card reader and packaging" width="640">
</p>

# EZ100PU：Apple Silicon macOS 驅動

讓 Castles EZ100PU（USB `0x0CA6:0x0010`）透過 macOS PCSC 介面供應用程式使用。
使用固定版本的 [ezIFD](https://github.com/drinkcat/ezIFD)，加入
[CCID 安全修補](patches/README.md)，並改善安裝、備份與移除流程。

**`prebuilt/` 保留的歷史 binary 不支援安裝。** `prebuilt/` 的舊檔案保留作為來源追溯，
不包含必要的 C 修補；installer 會拒絕它。請先從修補後的 source 建置，
或在 macOS CI 通過後檢視該次執行的 `driver-macos-arm64` artifact。

## 建置與檢查

需求：原生 arm64 macOS、Python 3.9 以上、Xcode Command Line Tools、Homebrew。
自動驗證範圍為 macOS arm64 建置與產物檢查，以及隔離環境的 regression tests。
實體讀卡機與網站端的完整流程仍需另行驗證。

取得你使用的 repository checkout 後，在專案根目錄執行：

```sh
./scripts/build-from-source.sh
```

建置使用獨立暫存目錄，保留之前的建置，不需要 sudo。缺少 Homebrew formula 時會先詢問，
已安裝的 libusb 若低於 1.0.30，則停止並提示升級。libusb 1.0.30 包含描述資訊解析的
記憶體安全與 Darwin concurrency 修正，參見其 [ChangeLog](https://github.com/libusb/libusb/blob/v1.0.30/ChangeLog)。

建置完成後，將輸出的 artifact 路徑填入以下指令：

```sh
./scripts/install.sh --check --artifact-dir /path/from/build/artifact
```

檢查不需要 sudo，也不修改系統。它會核對完整檔案清單、SHA-256、build metadata、
USB device match、arm64 架構與既有簽章。多出檔案、symlink、quarantine 或驗證失敗都會停止。

Build metadata 記錄 source commit、patch SHA-256、libusb 版本與 binary SHA-256。
它方便檢查建置輸入，不是簽發者認證；請審查並信任取得 artifact 的來源。

## 安裝

完成 source 與 artifact 檢視後：

```sh
sudo ./scripts/install.sh --artifact-dir /path/from/build/artifact
```

安裝流程會：

1. 在修改系統前驗證 artifact，並再次驗證放入 root 管理目錄後的副本。
2. 拒絕非 root 擁有、可由 group／其他使用者寫入，或含 symlink 的安裝路徑。
3. 將既有 `ifd-ez.bundle` 與衝突的 `ezusb.bundle` 移至備份，然後放入新驅動。
4. 寫入安裝紀錄；一般寫入失敗會嘗試還原之前的狀態。

修改範圍：

| 路徑 | 用途 |
| --- | --- |
| `/usr/local/libexec/SmartCardServices/drivers/ifd-ez.bundle` | 安裝驅動 |
| `/usr/local/libexec/SmartCardServices/drivers/ezusb.bundle` | 存在時移入備份，避免與新驅動衝突 |
| `/private/var/db/ez100pu-apple-silicon/` | root 管理的安裝紀錄、操作鎖與備份 |

Installer 不重新簽署輸入、不清除 quarantine／其他 xattr，也不強制重啟 daemon。
簽章僅在一般使用者建置新產物時產生。安裝後拔插讀卡機；若仍使用舊驅動，重新開機。

```sh
./scripts/verify.sh
```

驗證只列舉指定讀卡機，不讀取 PIN、憑證或卡片內容，也不輸出其他讀卡機名稱。
它不等於完成健保卡、自然人憑證或網站端的端到端測試。

## 移除與還原

```sh
sudo ./scripts/uninstall.sh
```

只移除與安裝紀錄相符的驅動，並還原初次安裝前保留的驅動。重複安裝不會把「原始備份」
改成前一版的本專案驅動。若檔案已被其他程式修改，或 vendor 還原位置已被占用，則停止，
避免覆蓋或誤刪。舊 installer 沒有建立紀錄的安裝也會拒絕自動移除。

備份及已移除的本專案驅動會保留在上表的 state 目錄，程式會印出路徑供人工檢視。
因此移除後可停止使用此驅動，但不會自動清除備份。不要在仍可能需要還原時刪除這些資料。

停電、SIGKILL 或系統崩潰無法保證自動 rollback；遇到殘留的 `lock` 或未完成交易時，
先依 [復原說明](docs/HOWTO.md) 檢視備份。程式不會自動解除舊鎖。

## 網站元件與常見問題

本專案提供讀卡機驅動。自然人憑證等網站所需的 HiPKI Local Server／網頁元件，
須依服務的官方說明另外安裝；可參考 [MOICA 網頁元件下載頁](https://moica.nat.gov.tw/rac_plugin.html)。
讀卡機可列舉不代表網站元件、卡片或憑證的驗證已完成。

| 狀況 | 建議處理 |
| --- | --- |
| USB 層未顯示 EZ100PU | 檢查接線、連接埠與讀卡機 |
| 安裝後尚未列舉讀卡機 | 拔插讀卡機；若 daemon 仍使用舊驅動，重新開機 |
| 可列舉讀卡機，但網站沒有顯示 | 重新啟動網站元件並重新載入頁面 |
| HiCOS 更新後無法使用 | 檢查是否重新出現 `ezusb.bundle`；重新安裝時仍須提供 artifact 路徑 |

Apple 內建 driver 位於受 SIP 保護的 `/usr/libexec/SmartCardServices/drivers/`；
本專案使用第三方 driver 目錄，不需要停用 SIP。

## 測試與限制

```sh
python3 -m unittest discover -s tests -v
shellcheck scripts/*.sh
```

CI 另外檢查修補可套用至固定 source、C 語法與隔離 transport 的 regression tests，
以及 macOS arm64 完整建置與 artifact 驗證。CI 不安裝驅動，也不接觸讀卡機。

驅動使用 ezIFD 的 CCID 1.5.5 source base，加上 `patches/` 列出的 backports，
並未包含後續 CCID 的所有變更。
上游後續的 concurrency／lifetime 變更仍需進一步審查，實體 Apple Silicon 環境也仍需驗證。
不能宣稱已排除所有安全問題。修補來源與範圍列於 [patches/README.md](patches/README.md)。

## 來源與授權

驅動：ezIFD／CCID，LGPL-2.1-or-later；靜態連結的 libusb 亦依其 LGPL 條款散布。
驅動來源作者為 Nicolas Boichat（drinkcat）與 Ludovic Rousseau。
本專案的包裝與工具：MIT。原始 binary、修改與對應 source 詳見 [NOTICE.md](NOTICE.md)。
本專案與 Castles、Apple、中華電信及 HiCOS／HiPKI 無隸屬關係。
