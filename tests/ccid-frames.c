/* Exercise the actual patched commands.c with a mock USB transport, no hardware. */
#include <config.h>
#define NO_LOG 1
#include "commands.c"
#include <assert.h>
#include <stdio.h>

static unsigned char frame[256];
static unsigned int frame_size;
status_t WriteUSB(CcidDesc *r, unsigned int n, unsigned char *p) {
    (void)r; (void)n; (void)p; return STATUS_SUCCESS;
}
status_t ReadUSB(CcidDesc *r, unsigned int *n, unsigned char *p, int seq) {
    (void)r; (void)seq;
    assert(frame_size <= *n);
    memcpy(p, frame, frame_size); *n = frame_size; return STATUS_SUCCESS;
}
int ControlUSB(CcidDesc *r, int a, int b, int c, unsigned char *p, unsigned int n) {
    (void)r; (void)a; (void)b; (void)c; (void)p; (void)n; return -1;
}
void ccid_error(int level, int error, const char *file, int line, const char *fn) {
    (void)level; (void)error; (void)file; (void)line; (void)fn;
}
int main(void) {
    CcidDesc r = {0};
    unsigned char seq = 0, output[MAX_ATR_SIZE], command[10] = {0};
    r.device.ccid.pbSeq = &seq;
    r.device.ccid.readerID = CASTLE_EZUSB;
    r.device.ccid.bVoltageSupport = 1;
    for (unsigned int declared = 0; declared < 128; ++declared) {
        for (unsigned int actual = 0; actual <= MAX_ATR_SIZE + 1; ++actual) {
            memset(frame, 0, sizeof frame);
            memset(output, 0xA5, sizeof output);
            frame_size = 10 + actual;
            frame[0] = RDR_to_PC_DataBlock;
            set_length(declared, frame, &r.device.ccid);
            if (actual > 1) frame[11] = 0x3b;
            unsigned int capacity = sizeof output;
            RESPONSECODE result = CmdPowerOn(&r, &capacity, output, 1);
            if (declared == 0 || declared > actual)
                assert(result == IFD_COMMUNICATION_ERROR);
            else {
                assert(result == IFD_SUCCESS);
                assert(capacity == declared - 1);
                if (capacity) assert(output[0] == 0x3b);
            }
        }
    }
    /* Incomplete headers, malicious huge lengths, and incorrect ATR prefix. */
    for (unsigned int n = 0; n < 10; ++n) {
        frame_size = n;
        unsigned int capacity = sizeof output;
        assert(CmdPowerOn(&r, &capacity, output, 1) == IFD_COMMUNICATION_ERROR);
    }
    frame_size = 12;
    set_length(0xffffffffU, frame, &r.device.ccid);
    unsigned int capacity = sizeof output;
    assert(CmdPowerOn(&r, &capacity, output, 1) == IFD_COMMUNICATION_ERROR);
    set_length(2, frame, &r.device.ccid); frame[10] = 1;
    assert(CmdPowerOn(&r, &capacity, output, 1) == IFD_COMMUNICATION_ERROR);
    for (unsigned int id = 0; id < 2; ++id) {
        r.device.ccid.readerID = id ? CASTLE_EZUSB : 0;
        set_length(0x12345678, command, &r.device.ccid);
        assert(command[1] == (id ? 0x12 : 0x78));
        assert(get_length(command, &r.device.ccid) == 0x12345678);
    }
    /* CCID_Receive must fail before copying a short payload. */
    memset(frame, 0, sizeof frame); frame_size = 11;
    r.device.ccid.readerID = CASTLE_EZUSB;
    set_length(128, frame, &r.device.ccid);
    capacity = sizeof output;
    assert(CCID_Receive(&r, &capacity, output, NULL) == IFD_COMMUNICATION_ERROR);
    /* Escape uses the same bounded, endian-aware framing. */
    capacity = sizeof output;
    assert(CmdEscape(&r, command, 1, output, &capacity, 0) == IFD_COMMUNICATION_ERROR);
    puts("CCID framing regression tests passed (4,608 ATR combinations plus malformed frames).");
    return 0;
}
