; Split off the IRQ handler so the stock keyboard and interrupt addresses stay fixed.
;@ key key
    .segment "KEYBOARD"
;@ stt1 stt1
    .segment "TAPEIRQ"
