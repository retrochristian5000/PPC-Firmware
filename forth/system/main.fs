\ tag: misc useful functions
\ 
\ Open Firmware Startup
\ 
\ Copyright (C) 2003 Samuel Rydh
\ 
\ See the file "COPYING" for further information about
\ the copyright and warranty status of this work.
\ 

variable PREPOST-list
variable POST-list
variable SYSTEM-list
variable DIAG-list

: PREPOST-initializer ( xt -- )
  PREPOST-list list-add ,
;

: POST-initializer ( xt -- )
  POST-list list-add ,
;

: SYSTEM-initializer ( xt -- )
  SYSTEM-list list-add ,
;

: DIAG-initializer ( xt -- )
  DIAG-list list-add ,
;


\ OpenFirmware entrypoint
: initialize-of ( startmem endmem -- )
  initialize-forth

  PREPOST-list begin list-get while @ execute repeat
  POST-list begin list-get while @ execute repeat
  SYSTEM-list begin list-get while @ execute repeat

  \ evaluate nvramrc script
  use-nvramrc? if
    nvramrc evaluate
  then

  \ probe-all etc.
  suppress-banner? 0= if
    probe-all
    install-console
    banner
  then

  DIAG-list begin list-get while @ execute repeat

  auto-boot? if
    \ Optional platform hook: 0 = normal, 1 = one-shot boot, 2 = prompt.
    s" platform-startup-keys" $find if execute else 2drop 0 then
    dup 2 = if
      drop
    else
      1 = if s" boot" evaluate else boot-command evaluate then
    then
  then

  outer-interpreter
;
