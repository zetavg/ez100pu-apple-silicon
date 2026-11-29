#!/bin/bash
# Read-only basic diagnostics. This does not read a card, PIN, or certificate.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
[[ $(uname -s) == Darwin ]] || { echo 'macOS only' >&2; exit 1; }
[[ $EUID -ne 0 ]] || { echo 'Run without sudo.' >&2; exit 1; }
BUNDLE=/usr/local/libexec/SmartCardServices/drivers/ifd-ez.bundle
[[ -d $BUNDLE && ! -L $BUNDLE ]] || { echo 'No regular driver bundle installed.' >&2; exit 1; }
codesign --verify --strict --deep "$BUNDLE"
[[ ! -e /usr/local/libexec/SmartCardServices/drivers/ezusb.bundle && ! -L /usr/local/libexec/SmartCardServices/drivers/ezusb.bundle ]] || {
  echo 'Conflicting vendor driver present. Review it before using --disable-vendor.' >&2; exit 1;
}
# Parse structured output and inspect only the reader list, not driver registrations.
# shellcheck disable=SC2016 # The single-quoted program is Perl, not shell.
system_profiler SPSmartCardsDataType -json | /usr/bin/env -i PATH="$PATH" /usr/bin/perl -MJSON::PP -e '
  local $/; my $data = decode_json(<STDIN>);
  my $found = 0;
  sub visit {
    my ($node, $in_readers) = @_;
    if (ref($node) eq "HASH") {
      for my $key (keys %$node) {
        visit($node->{$key}, $in_readers || $key eq "smartcard_readers");
      }
    } elsif (ref($node) eq "ARRAY") { visit($_, $in_readers) for @$node; }
    elsif ($in_readers && defined($node) && $node =~ /CASTLES EZUSB|EZ100PU/i) { $found = 1; }
  }
  visit($data, 0);
  if (!$found) { print STDERR "EZ100PU not listed among smart-card readers. Reboot and reconnect it.\n"; exit 1; }
  print "EZ100PU listed by macOS. Test the card separately in your intended application.\n";
'
