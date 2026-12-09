# OTP Delivery Boundary

Module 02 owns OTP generation, validation, expiry and challenge state. Module 07 only transports a protected payload supplied through the internal identity-delivery contract. The payload is encrypted into the delivery attempt with an expiry timestamp and is not exposed through inbox APIs or normal template previews.

Module 07 never verifies OTPs, activates users, issues credentials or treats delivery failure as verification success. The current implementation is an internal contract foundation and requires end-to-end Module 02 integration tests before production use.
