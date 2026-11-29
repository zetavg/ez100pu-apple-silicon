/* Driver regression checks with an in-memory transport; no device I/O. */
#include <config.h>
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#include <pcsclite.h>
#include <ifdhandler.h>
#include "ccid.h"
#include "defs.h"
#include "commands.h"
#include "openct/proto-t1.h"

_Atomic int LogLevel = 0;
void log_xxd(int priority, const char *message, const unsigned char *buffer, int size) {}

static _ccid_descriptor descriptor;
static unsigned char sequence;
static unsigned char reply[32];
static unsigned int reply_size;

_ccid_descriptor *get_ccid_descriptor(unsigned int index) { return &descriptor; }
void ccid_error(int level, int code, const char *file, int line, const char *function) {}
status_t WriteUSB(unsigned int index, unsigned int length, unsigned char *bytes)
{ return STATUS_SUCCESS; }
status_t ReadUSB(unsigned int index, unsigned int *length, unsigned char *bytes, int seq)
{
    assert(*length >= reply_size);
    memcpy(bytes, reply, reply_size);
    *length = reply_size;
    return STATUS_SUCCESS;
}
int ControlUSB(int index, int type, int request, int value, unsigned char *bytes, unsigned int size)
{ assert(0 && "ICCD transport must not be used by this fixture"); return -1; }

static void setup_reply(unsigned int declared, unsigned int received)
{
    memset(reply, 0, sizeof(reply));
    reply[4] = declared; /* EZUSB length encoding, for these small fixtures. */
    reply_size = 10 + received;
    descriptor.ezusb = true;
    descriptor.pbSeq = &sequence;
}

int main(void)
{
    unsigned char out[16];
    unsigned int size;
    t1_state_t t1 = {0};
    assert(t1_set_param(&t1, IFD_PROTOCOL_T1_IFSC, 32) == 0);
    assert(t1.ifsc == 32);
    assert(t1_set_param(&t1, IFD_PROTOCOL_T1_IFSC, 255) == -1);
    assert(t1.ifsc == 32);
    assert(CCID_Transmit(0, CMD_BUF_SIZE + 1, NULL, 0, 0) == IFD_COMMUNICATION_ERROR);

    setup_reply(2, 2);
    reply[10] = 'O'; reply[11] = 'K'; size = sizeof(out);
    assert(CmdNull(0, &size, out) == IFD_SUCCESS);
    assert(size == 2 && memcmp(out, "OK", 2) == 0);
    setup_reply(3, 2); size = sizeof(out);
    assert(CmdNull(0, &size, out) == IFD_COMMUNICATION_ERROR);

    setup_reply(3, 3); reply[10] = 0; reply[11] = 0x3b; reply[12] = 0;
    size = sizeof(out);
    assert(CmdPowerOn(0, &size, out, 1) == IFD_SUCCESS);
    assert(size == 2 && out[0] == 0x3b);
    setup_reply(3, 2); size = sizeof(out);
    assert(CmdPowerOn(0, &size, out, 1) == IFD_COMMUNICATION_ERROR);
    setup_reply(0, 0); size = sizeof(out);
    assert(CmdPowerOn(0, &size, out, 1) == IFD_COMMUNICATION_ERROR);
    return 0;
}
