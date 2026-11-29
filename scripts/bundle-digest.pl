#!/usr/bin/perl
use strict;
use warnings;
use FindBin;
use Digest::SHA qw(sha256_hex);
require "$FindBin::Bin/driver-manager.pl";
my $path = shift // die "Usage: bundle-digest.pl BUNDLE\n";
my $hashes = bundle_hashes($path);
print sha256_hex(join('', map { $hashes->{$_} }
    ('Contents/Info.plist', 'Contents/MacOS/libccid.dylib', 'Contents/_CodeSignature/CodeResources'))), "\n";
