// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <stop_token>
#include <string>

namespace nxrt::services::amiibo {

using Tag = std::array<uint8_t, 540>;

// Finds a single Switch Pro Controller on Bluetooth HID. The report mode is
// changed only while scanning, then restored before scan() returns.
std::wstring find_controller();
std::optional<Tag> scan(const std::wstring& path, std::stop_token stop);

} // namespace nxrt::services::amiibo
