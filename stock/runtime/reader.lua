-- Read-only display data for KPP in the isolated ARM emulator. There is
-- no account, token, sign-in or registration operation on this source.
local lipc = require("liblipclua")
local ui = assert(lipc.init("com.lab126.amazonRegistrationService"))
local properties = {}
local reader = {
    isRegistered = 1, isRegistrationPending = 0, isDeviceFreshUnregistered = 0,
    GetUserName = "Offline Reader", GetUserGivenName = "Reader",
    GetDeviceName = "Offline Scribe", primaryUserId = "LOCALREADER01",
    GetCOR = "US", GetMarketplace = "", getDeviceEmail = "", getRegisteredEmail = ""
}
for key, value in pairs(reader) do
    local register = type(value) == "number" and ui.register_int_property or ui.register_string_property
    local property = assert(register(ui, key, "r"))
    property.value = value
    properties[key] = property
end
-- This starts an event thread and returns. Keep its properties alive.
lipc.run_event_loop()
while true do os.execute("sleep 3600") end
