@echo on
if not exist build mkdir build

:: --- Optional: armor mitigation fix (changes gameplay, not in the original game) ---
:: Asks once. To skip the question run "build.bat Y" or "build.bat N".
set "ARMOR_FIX="
if /I "%~1"=="Y" set ARMOR_FIX=1
if /I "%~1"=="N" set ARMOR_FIX=0
if not defined ARMOR_FIX (
  choice /C YN /M "Do you wish to apply the armor mitigation fix?"
  if errorlevel 2 (set ARMOR_FIX=0) else (set ARMOR_FIX=1)
)
if "%ARMOR_FIX%"=="1" (echo Armor mitigation fix: ON) else (echo Armor mitigation fix: OFF - original armor behaviour)

:: --- Patch version drawn on the title screen (0.0.0 to 99.99.99) ---
:: Asks once; Enter keeps the last version. To skip the question run "build.bat Y 1.0.7".
:: Draws into build\245144_title.bmp - assets\245144.bmp itself is not changed.
python tools\title_version.py "%~2" || goto :error

:: --- 1. Standard Game Assets ---
tools\g1.exe assets\BattleMenu.bmp build\BattleMenuTile.bin build\BattleMenuMap.bin
tools\lzss.exe -evo build\BattleMenuTile.bin
tools\c1.exe assets\BattleMenu.txt build\BattleMenuMap.bin build\BattleMenuMap.asm
:: story font (any palette order / bit depth works; replaces g2.exe)
python tools\font1bpp.py assets\Font.bmp build\Font.bin || goto :error
:: Convert the 16-color BMP into raw GBA tiles
tools\g4custom build\FontBattle_Tiles.bin assets\FontBattle.bmp

:: Compress the raw tiles
tools\lzss -evo build\FontBattle_Tiles.bin

:: --- 2. HUD & Menu Assets ---
:: 8-bit BMPs saved with a short palette (e.g. from Photoshop) confuse tools\g4; pad them to 256 colours first
python tools\fix_bmp_palette.py --build build.bat || goto :error
tools\g4 build\RMenu_t.bin assets\RMenu_TextBox.bmp assets\RMenu_ExpBar2.bmp assets\RMenu_ExpBar1.bmp assets\RMenu_Numbers.bmp assets\RMenu_Nav.bmp assets\RMenu_Items.bmp assets\RMenu_Bombs.bmp assets\RMenu_Karabon.bmp assets\RMenu_Unequip1.bmp assets\RMenu_Unequip2.bmp assets\RMenu_Armor1.bmp assets\RMenu_Armor2.bmp assets\RMenu_Armor3.bmp assets\RMenu_Armor4.bmp
tools\lzss -evo build\RMenu_t.bin

tools\g4 build\SaveLoad_t.bin assets\SaveLoad_TextBox.bmp assets\SaveLoad_Other.bmp assets\SaveLoad_Equipment.bmp assets\SaveLoad_Save.bmp assets\SaveLoad_Load.bmp assets\SaveLoad_BorderBig.bmp assets\SaveLoad_BorderSmall.bmp
tools\lzss -evo build\SaveLoad_t.bin

tools\g4 build\Radar_t.bin assets\Radar_Main.bmp assets\Radar_Icons.bmp assets\Radar_Numbers.bmp assets\Radar_Arrows.bmp assets\Radar_MapOn.bmp assets\Radar_MapOff.bmp assets\Radar_Text.bmp
tools\lzss -evo build\Radar_t.bin

tools\g4 build\Enc_t.bin assets\Enc_Blank.bmp assets\Enc_Numbers.bmp assets\Enc_Arrows.bmp assets\Enc_Main.bmp assets\Enc_Index.bmp assets\Enc_01.bmp assets\Enc_02.bmp assets\Enc_03.bmp assets\Enc_04.bmp assets\Enc_05.bmp assets\Enc_06.bmp assets\Enc_07.bmp assets\Enc_08.bmp assets\Enc_09.bmp assets\Enc_10.bmp assets\Enc_11.bmp assets\Enc_12.bmp assets\Enc_13.bmp assets\Enc_14.bmp assets\Enc_15.bmp assets\Enc_16.bmp assets\Enc_17.bmp assets\Enc_18.bmp assets\Enc_19.bmp assets\Enc_20.bmp assets\Enc_21.bmp assets\Enc_22.bmp assets\Enc_23.bmp assets\Enc_24.bmp assets\Enc_25.bmp assets\Enc_26.bmp assets\Enc_27.bmp assets\Enc_28.bmp assets\Enc_29.bmp assets\Enc_30.bmp assets\Enc_31.bmp assets\Enc_32.bmp assets\Enc_Unk.bmp
tools\lzss -evo build\Enc_t.bin

tools\g4 build\Album_t.bin assets\Album_TextBox.bmp assets\Album_Numbers.bmp assets\Album_Main.bmp assets\Album_Box.bmp
tools\lzss -evo build\Album_t.bin

tools\g4 build\HUD_t.bin assets\HUD_Misc.bmp assets\HUD_Bombs.bmp assets\HUD_Main.bmp assets\HUD_Boss.bmp assets\HUD_Stars.bmp assets\HUD_Flames.bmp assets\HUD_Flames2.bmp assets\HUD_Pause.bmp
tools\lzss -evo build\HUD_t.bin

tools\g4 build\Fusion_t.bin assets\Fusion_Numbers.bmp assets\Fusion_TextBox.bmp assets\Fusion_Main.bmp
tools\lzss -evo build\Fusion_t.bin

tools\g4 build\GameOver_t.bin assets\GameOver.bmp
tools\lzss -evo build\GameOver_t.bin

tools\g4 build\HUD2_t.bin assets\HUD2_Main.bmp assets\HUD2_Pause.bmp
tools\lzss -evo build\HUD2_t.bin

tools\g4 build\BomberHall_t.bin assets\BomberHall_Main.bmp assets\BomberHall_Text.bmp assets\BomberHall_Numbers.bmp assets\BomberHall_Numbers2.bmp
tools\lzss -evo build\BomberHall_t.bin

tools\g4 build\BHallCert_t.bin assets\BHallCert_Main.bmp assets\BHallCert_Portrait.bmp assets\BHallCert_Numbers.bmp assets\BHallCert_Rank.bmp
tools\lzss -evo build\BHallCert_t.bin

tools\g4 build\BHallBoard_t.bin assets\BHallBoard_Red.bmp assets\BHallBoard_Blue.bmp assets\BHallBoard_Numbers.bmp assets\BHallBoard_Ranks.bmp
tools\lzss -evo build\BHallBoard_t.bin

:: Title Screen
tools\decompile_to_tileset assets\241384.bmp extract\2447C4_m.bin build\2411A4_p.bin build\241384_t.bin
tools\lzss -evo build\241384_t.bin
copy extract\2447C4_m.bin build\2447C4_m.bin
tools\g4 build\245144_t.bin build\245144_title.bmp
tools\lzss -evo build\245144_t.bin
tools\g4custom build\245784_t.bin assets\245784.bmp
tools\lzss -evo build\245784_t.bin
tools\g4custom build\BattleTileSprite_t.bin assets\BattleTileSprite.bmp
tools\lzss -evo build\BattleTileSprite_t.bin

:: Cartridge Modes Translation
tools\g4custom build\CartModesTile.bin assets\CartModes_Editable.bmp
tools\lzss -evo build\CartModesTile.bin

:: Convert and compress the Pause graphic
tools\g4custom build\Pause_Tiles.bin assets\HUD_PauseMP.bmp
tools\lzss -evo build\Pause_Tiles.bin

:: Multiplayer Battle Text Sprites = fix tile slot ids, How? ASM
if exist sprites\MPText\MPText_sheet.bmp (
  tools\g4custom build\MPText_Tiles.bin sprites\MPText\MPText_sheet.bmp
) else (
  tools\g4custom build\MPText_Tiles.bin assets\MPText.bmp
)
tools\lzss -evo build\MPText_Tiles.bin
if exist sprites\MPClear\MPClear_sheet.bmp (
  tools\g4custom build\MPClear_Tiles.bin sprites\MPClear\MPClear_sheet.bmp
) else (
  tools\g4custom build\MPClear_Tiles.bin assets\MPClear.bmp
)
tools\lzss -evo build\MPClear_Tiles.bin
tools\g4custom build\DebugHurry_Tiles.bin assets\DebugHurry.bmp
tools\lzss -evo build\DebugHurry_Tiles.bin
if exist sprites\DebugTimeup\DebugTimeup_sheet.bmp (
  tools\g4custom build\DebugTimeup_Tiles.bin sprites\DebugTimeup\DebugTimeup_sheet.bmp
) else (
  tools\g4custom build\DebugTimeup_Tiles.bin assets\DebugTimeup.bmp
)
tools\lzss -evo build\DebugTimeup_Tiles.bin
if exist sprites\DebugTimeup\DebugDraw_sheet.bmp (
  tools\g4custom build\DebugDraw_Tiles.bin sprites\DebugTimeup\DebugDraw_sheet.bmp
) else (
  tools\g4custom build\DebugDraw_Tiles.bin assets\DebugDraw.bmp
)
tools\lzss -evo build\DebugDraw_Tiles.bin

:: Story Mode Minigame Text
tools\g4custom build\StoryMini_Tiles.bin assets\StoryMini.bmp
tools\lzss -evo build\StoryMini_Tiles.bin

:: Cub Race
tools\g4custom build\CubRace_Tiles.bin assets\CubRace.bmp
tools\lzss -evo build\CubRace_Tiles.bin
tools\g4 build\CubScoreTime_Tiles.bin assets\CubScoreTime.bmp
tools\lzss -evo build\CubScoreTime_Tiles.bin

:: Moto Jetter Mini Game
tools\g4custom build\MotoJet_Tiles.bin assets\MotoJet.bmp
tools\lzss -evo build\MotoJet_Tiles.bin
if exist sprites\MotoMini\MotoMini_sheet.bmp (
  tools\g4custom build\MotoMini_Tiles.bin sprites\MotoMini\MotoMini_sheet.bmp
) else (
  tools\g4custom build\MotoMini_Tiles.bin assets\MotoMini.bmp
)
tools\lzss -evo build\MotoMini_Tiles.bin

:: End credits
tools\g4custom build\EndCred_Tiles.bin assets\EndCred.bmp
tools\lzss -evo build\EndCred_Tiles.bin

:: Duel bonus minigame text (assets\BonusGolf.txt + assets\BonusGolf.bmp)
python tools\bonus_text.py || goto :error
tools\lzss -evo build\BonusGolfA_Tiles.bin
tools\lzss -evo build\BonusGolfB_Tiles.bin

:: Sprite frame layouts (sprites\frames\*.txt -> build\sprite_frames.asm)
python tools\spriteframes.py build || goto :error

:: --- 4. Final Injection ---
tools\armips.exe build.asm -stat -definelabel ARMOR_FIX %ARMOR_FIX% || goto :error
:: Make sure no script file overlaps the next one (and the text areas are still empty)
python tools\check_script.py --rom jetters_eng.gba || goto :error
tools\Atlas jetters_eng.gba script\jetters_000.txt
tools\Atlas jetters_eng.gba script\jetters_001.txt
tools\Atlas jetters_eng.gba script\jetters_002.txt
tools\Atlas jetters_eng.gba script\jetters_003.txt
tools\Atlas jetters_eng.gba script\jetters_004.txt
tools\Atlas jetters_eng.gba script\jetters_005.txt
tools\Atlas jetters_eng.gba script\jetters_006.txt
tools\Atlas jetters_eng.gba script\jetters_007.txt
tools\Atlas jetters_eng.gba script\jetters_008.txt
tools\Atlas jetters_eng.gba script\jetters_009.txt
tools\Atlas jetters_eng.gba script\jetters_010.txt
tools\Atlas jetters_eng.gba script\jetters_011.txt
tools\Atlas jetters_eng.gba script\jetters_012.txt
tools\Atlas jetters_eng.gba script\jetters_013.txt

tools\flips --create --ips jetters.gba jetters_eng.gba jetters_eng.ips
tools\flips --create --bps-linear jetters.gba jetters_eng.gba jetters_eng.bps
tools\flips --create --bps-delta jetters.gba jetters_eng.gba jetters_eng_delta.bps
tools\ups diff --base jetters.gba --modified jetters_eng.gba --output jettersENGPATCH.ups

echo Build Complete!
pause
goto :eof

:error
echo Build stopped - see the message above.
pause
exit /b 1