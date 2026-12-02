; Armor fix (original game bug)
;
; Hard Armor / Gold Armor are meant to lower the damage Bomberman takes, but
; the story-mode damage routine (0x08032F5C) only applied them to enemy hits.
; Standing in bomb fire set the damage to 2 and then jumped straight past the
; armor check, so bomb blasts always took 2 hearts, armor or not.
;
; Armor check (unchanged, 0x08032FA6): Gold Armor -2, else Hard Armor -1,
; never less than 1. With this fix a bomb blast does 1 heart with either armor
; (2 without), the same as every other hit already worked.
;
; The old code was:  lsl r0,r0,#16 / cmp r0,#0 / beq exit / mov r4,#2 (falls into "take damage")
; The lsl is not needed (the fire check returns a 16-bit value), which frees
; the 2 bytes for a branch back to the armor check.

.thumb
.org 0x08032FEE
  cmp   r0, #0
  beq   0x08033006        ; not standing in fire: no damage
  mov   r4, #2            ; bomb fire damage
  b     0x08032FA6        ; -> armor reduction, then take damage
