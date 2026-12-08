"""Declared codec/profile/entrypoint records.

Stock libva discovers these by probing silicon: vaQueryConfigProfiles
asks the loaded backend driver what the chip implements, so the answer
changes per generation (iHD on one Intel generation, i965 on another).
In the field build there is nothing to probe — the codec set is
DECLARED data, below, named after the VAProfile*/VAEntrypoint* names
in libva's va/va.h. A record here names a capability; it does not
implement a codec. No decoding or encoding of any bitstream happens
anywhere in this package.
"""
# Entrypoint names (from va.h): VLD = decode, EncSlice/EncSliceLP/
# EncPicture = encode, VideoProc = processing.
DECLARED_PROFILES = {
    "VAProfileH264ConstrainedBaseline": ["VAEntrypointVLD", "VAEntrypointEncSlice", "VAEntrypointEncSliceLP"],
    "VAProfileH264Main": ["VAEntrypointVLD", "VAEntrypointEncSlice", "VAEntrypointEncSliceLP"],
    "VAProfileH264High": ["VAEntrypointVLD", "VAEntrypointEncSlice"],
    "VAProfileHEVCMain": ["VAEntrypointVLD", "VAEntrypointEncSlice"],
    "VAProfileHEVCMain10": ["VAEntrypointVLD", "VAEntrypointEncSlice"],
    "VAProfileVP9Profile0": ["VAEntrypointVLD"],
    "VAProfileVP9Profile2": ["VAEntrypointVLD"],
    "VAProfileAV1Profile0": ["VAEntrypointVLD", "VAEntrypointEncSlice"],
    "VAProfileJPEGBaseline": ["VAEntrypointVLD", "VAEntrypointEncPicture"],
    "VAProfileMPEG2Main": ["VAEntrypointVLD"],
    "VAProfileNone": ["VAEntrypointVideoProc"],
}
# Operation a picture dispatch names, per entrypoint. Naming only.
ENTRYPOINT_OPERATION = {
    "VAEntrypointVLD": "decode",
    "VAEntrypointEncSlice": "encode",
    "VAEntrypointEncSliceLP": "encode",
    "VAEntrypointEncPicture": "encode",
    "VAEntrypointVideoProc": "videoproc",
}

def query_config_profiles():
    """vaQueryConfigProfiles: the declared profile set, in order."""
    return list(DECLARED_PROFILES.keys())

def query_config_entrypoints(profile):
    """vaQueryConfigEntrypoints: declared entrypoints for a profile."""
    if profile not in DECLARED_PROFILES:
        raise KeyError(f"undeclared profile: {profile}")
    return list(DECLARED_PROFILES[profile])
