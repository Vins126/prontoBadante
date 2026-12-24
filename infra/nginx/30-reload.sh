#!/bin/sh
# certbot renews the certificate in another container: nginx reads it again twice a day.
(while sleep 43200; do nginx -s reload; done) &
